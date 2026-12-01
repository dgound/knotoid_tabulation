use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicUsize, Ordering},
};

static NEXT: AtomicUsize = AtomicUsize::new(0);

const A: &str = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6";
const B: &str = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t-+----\t6";
const CURRENT_SETTINGS: &str =
    "classifier-v5 mode=false first=0 second=6 seed=7 involution=true affine=8 complete_through=None W1W2-v1";

struct Case {
    dir: PathBuf,
    input: PathBuf,
    output: PathBuf,
    checkpoint: PathBuf,
    minimality: PathBuf,
    separations: PathBuf,
}

impl Case {
    fn new(rows: &[(&str, &str)]) -> Self {
        let dir = std::env::temp_dir().join(format!(
            "knotoid-consolidation-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&dir).unwrap();
        let input = dir.join("input.tsv");
        let mut contents = String::new();
        for (code, status) in rows {
            let f: Vec<_> = code.split('\t').collect();
            contents.push_str(&format!("{}\t{}\t{}\tp\t{}\n", f[0], f[1], f[2], status));
        }
        fs::write(&input, &contents).unwrap();
        let case = Self {
            input,
            output: dir.join("output.tsv"),
            checkpoint: dir.join("state.bin"),
            minimality: dir.join("minimality.tsv"),
            separations: dir.join("separations.tsv"),
            dir,
        };
        case.write_minimality(rows, &contents, &vec![6; rows.len()]);
        case
    }

    fn write_minimality(&self, rows: &[(&str, &str)], input: &str, minima: &[usize]) {
        assert_eq!(rows.len(), minima.len());
        let mut text = format!(
            "# schema=knotoid-minimality-v1\n# lower_max_crossings=5\n# symmetry_images=8\n# polynomial_key=knotoid-laurent-exact-v1\n# polynomial_engine=knotoID_cpp-frontier-exact-v1\n# reference_id={}\nrow\tgauss_code\tcrossing_signs\texterior_arcs\tpartition\torbit_key\tminimum_crossings\n",
            "ab".repeat(32)
        );
        for (i, ((code, _), minimum)) in rows.iter().zip(minima).enumerate() {
            let fields: Vec<_> = code.split('\t').collect();
            text.push_str(&format!(
                "{}\t{}\t{}\t{}\tp\t{}\t{}\n",
                i + 1,
                fields[0],
                fields[1],
                fields[2],
                "cd".repeat(32),
                minimum
            ));
        }
        assert_eq!(input.lines().count(), rows.len());
        fs::write(&self.minimality, text).unwrap();
    }

    fn write_separations(&self, rows: &[(&str, &str)]) {
        let mut text = format!(
            "#schema=knotoid-separations-v1\n#symmetry_images=8\n#report_sha256={}\n#manifest_sha256={}\n#source_identity={}\nleft_row\tright_row\tleft_gauss\tleft_signs\tleft_exterior\tright_gauss\tright_signs\tright_exterior\tevidence_id\n",
            "a".repeat(64), "b".repeat(64), "c".repeat(64)
        );
        for (pair, evidence) in rows {
            let ids: Vec<_> = pair.split(',').collect();
            let source_rows: Vec<_> = fs::read_to_string(&self.input)
                .unwrap()
                .lines()
                .map(|line| {
                    let fields: Vec<_> = line.split('\t').collect();
                    format!("{}\t{}\t{}", fields[0], fields[1], fields[2])
                })
                .collect();
            let left = &source_rows[ids[0].parse::<usize>().unwrap() - 1];
            let right = &source_rows[ids[1].parse::<usize>().unwrap() - 1];
            let l: Vec<_> = left.split('\t').collect();
            let r: Vec<_> = right.split('\t').collect();
            text.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                ids[0], ids[1], l[0], l[1], l[2], r[0], r[1], r[2], evidence
            ));
        }
        fs::write(&self.separations, text).unwrap();
    }

    fn legacy_consolidated_settings(&self) -> String {
        let minimality = fs::read_to_string(&self.minimality).unwrap();
        let separations = fs::read_to_string(&self.separations).unwrap();
        format!("{}\nminimality-sidecar-v1-bytes={}\n{}\nseparations-sidecar-v1-bytes={}\n{}", CURRENT_SETTINGS, minimality.len(), minimality, separations.len(), separations)
    }

    fn run(&self, extra: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args([
                "classify",
                self.input.to_str().unwrap(),
                "0",
                "6",
                "7",
                "--resume",
                "--checkpoint",
                self.checkpoint.to_str().unwrap(),
                "--output",
                self.output.to_str().unwrap(),
                "--involution",
                "--minimality",
                self.minimality.to_str().unwrap(),
                "--consolidate-targets",
                "--separations",
                self.separations.to_str().unwrap(),
            ])
            .args(extra)
            .output()
            .unwrap()
    }

    fn outputs(&self, suffix: &str) -> String {
        fs::read_to_string(format!("{}{}", self.output.display(), suffix)).unwrap()
    }
}

fn run_classifier(case: &Case, checkpoint: &PathBuf, output: &PathBuf, extra: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_knotoid"))
        .args([
            "classify",
            case.input.to_str().unwrap(),
            "0",
            "6",
            "7",
            "--max-rounds",
            "0",
            "--checkpoint",
            checkpoint.to_str().unwrap(),
            "--output",
            output.to_str().unwrap(),
            "--involution",
            "--minimality",
            case.minimality.to_str().unwrap(),
            "--separations",
            case.separations.to_str().unwrap(),
        ])
        .args(extra)
        .output()
        .unwrap()
}

fn write_known_prime_sidecar(path: &PathBuf, name: &str, code: &str) -> String {
    let fields: Vec<_> = code.split('\t').collect();
    let bytes = format!(
        "#schema=knotoid-known-primes-v1\n#catalog_status=prime\n#scope=prime_rows_only\n#symmetry_images=8\n#catalog_sha256={}\n#entry_count=1\nname\tgc1\tgc2\tgc3\n{}\t{}\t{}\t{}\n",
        "ab".repeat(32), name, fields[0], fields[1], fields[2]
    );
    fs::write(path, &bytes).unwrap();
    bytes
}

fn checkpoint_fields(path: &PathBuf) -> (usize, usize, Vec<String>, Vec<String>, String) {
    let bytes = fs::read(path).unwrap();
    let mut at = b"KNOTOID_CHECKPOINT_V2".len();
    fn read_string(bytes: &[u8], at: &mut usize) -> String {
        let len = u64::from_le_bytes(bytes[*at..*at + 8].try_into().unwrap()) as usize;
        *at += 8;
        let value = String::from_utf8(bytes[*at..*at + len].to_vec()).unwrap();
        *at += len;
        value
    }
    let _input = read_string(&bytes, &mut at);
    let settings = read_string(&bytes, &mut at);
    let read_num = |at: &mut usize| {
        let value = u64::from_le_bytes(bytes[*at..*at + 8].try_into().unwrap()) as usize;
        *at += 8;
        value
    };
    let round = read_num(&mut at);
    let stable = read_num(&mut at);
    let count = read_num(&mut at);
    let mut statuses = Vec::new();
    let mut targets = Vec::new();
    for _ in 0..count {
        let _gc = read_string(&bytes, &mut at);
        let _partition = read_string(&bytes, &mut at);
        statuses.push(read_string(&bytes, &mut at));
        let _diagnostic = read_string(&bytes, &mut at);
        targets.push(read_string(&bytes, &mut at));
        let _affine = read_string(&bytes, &mut at);
    }
    (round, stable, statuses, targets, settings)
}

impl Drop for Case {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

fn put_string(out: &mut Vec<u8>, value: &str) {
    out.extend_from_slice(&(value.len() as u64).to_le_bytes());
    out.extend_from_slice(value.as_bytes());
}

fn write_old_checkpoint(case: &Case, rows: &[(&str, &str, &str)]) {
    write_old_checkpoint_with_settings(
        case,
        rows,
        &vec!["old checkpoint diagnostic"; rows.len()],
        &case.legacy_consolidated_settings(),
    );
}

fn write_old_checkpoint_diagnostics(
    case: &Case,
    rows: &[(&str, &str, &str)],
    diagnostics: &[&str],
) {
    write_old_checkpoint_with_settings(
        case,
        rows,
        diagnostics,
        &case.legacy_consolidated_settings(),
    );
}

fn write_old_checkpoint_with_settings(
    case: &Case,
    rows: &[(&str, &str, &str)],
    diagnostics: &[&str],
    settings: &str,
) {
    assert_eq!(rows.len(), diagnostics.len());
    let input = fs::read_to_string(&case.input).unwrap();
    let mut bytes = b"KNOTOID_CHECKPOINT_V2".to_vec();
    put_string(&mut bytes, &input);
    put_string(&mut bytes, settings);
    bytes.extend_from_slice(&0u64.to_le_bytes()); // round
    bytes.extend_from_slice(&0u64.to_le_bytes()); // stable rounds
    bytes.extend_from_slice(&(rows.len() as u64).to_le_bytes());
    for ((code, status, target), diagnostic) in rows.iter().zip(diagnostics) {
        let fields: Vec<_> = code.split('\t').collect();
        put_string(
            &mut bytes,
            &format!("{}\t{}\t{}", fields[0], fields[1], fields[2]),
        );
        put_string(&mut bytes, "p");
        put_string(&mut bytes, status);
        put_string(&mut bytes, diagnostic);
        put_string(&mut bytes, target);
        put_string(&mut bytes, "");
    }
    fs::write(&case.checkpoint, bytes).unwrap();
}

fn run_ok(output: Output) -> String {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    String::from_utf8_lossy(&output.stderr).into_owned()
}

#[test]
fn imported_all_eight_exclusion_is_source_bound_and_classified() {
    let rows = [(A, "unresolved"), (B, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[("1,2", "report:1:2")]);
    write_old_checkpoint(&case, &[(A, "unresolved", ""), (B, "unresolved", "")]);
    run_ok(case.run(&["--max-rounds", "0"]));
    let report = case.outputs(".consolidation.tsv");
    assert!(report.contains("#classes=2; source_rows=2; imported_separations=1"));
    assert!(report.contains("\tcandidate_prime\t"));
    assert!(!report.contains("separated_representative"));
    assert!(!PathBuf::from(format!("{}.pre_v2_migration", case.checkpoint.display())).exists());
}

#[test]
fn same_component_separation_fails_before_checkpoint_mutation() {
    let rows = [(A, "unresolved"), (A, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[("1,2", "conflict")]);
    write_old_checkpoint(&case, &[(A, "unresolved", ""), (A, "unresolved", "")]);
    let before = fs::read(&case.checkpoint).unwrap();
    let result = case.run(&["--max-rounds", "0"]);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr)
        .contains("contradicts their consolidated component"));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before);
    assert!(!PathBuf::from(format!("{}.pre_v2_migration", case.checkpoint.display())).exists());
}

#[test]
fn previous_classifier_settings_are_rejected_without_checkpoint_mutation() {
    let rows = [(A, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[]);
    write_old_checkpoint_with_settings(
        &case,
        &[(A, "composite", "")],
        &["consolidated_composite_screen_v1=positive"],
        "classifier-v4 mode=false first=0 second=6 seed=7 involution=true affine=8 W1W2-v1",
    );
    let before = fs::read(&case.checkpoint).unwrap();
    let result = case.run(&["--max-rounds", "0"]);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("resume settings or pinned sidecar bytes differ"));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before);
}

#[test]
fn zero_round_resume_is_byte_stable_and_changed_evidence_is_rejected() {
    let rows = [(A, "unresolved"), (B, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[("1,2", "edge")]);
    write_old_checkpoint(&case, &[(A, "unresolved", ""), (B, "unresolved", "")]);
    run_ok(case.run(&["--max-rounds", "0"]));
    let after_first_run = fs::read(&case.checkpoint).unwrap();
    let report_after_first =
        fs::read(format!("{}.consolidation.tsv", case.output.display())).unwrap();
    let diagnostics_after_first =
        fs::read(format!("{}.diagnostics.tsv", case.output.display())).unwrap();
    run_ok(case.run(&["--resume", "--max-rounds", "0"]));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), after_first_run);
    assert_eq!(
        fs::read(format!("{}.consolidation.tsv", case.output.display())).unwrap(),
        report_after_first
    );
    assert_eq!(
        fs::read(format!("{}.diagnostics.tsv", case.output.display())).unwrap(),
        diagnostics_after_first
    );
    let mut changed = fs::read_to_string(&case.separations).unwrap();
    changed = changed.replace("#report_sha256=aaaa", "#report_sha256=dddd");
    fs::write(&case.separations, changed).unwrap();
    let failed = case.run(&["--resume", "--max-rounds", "0"]);
    assert!(!failed.status.success());
    assert_eq!(fs::read(&case.checkpoint).unwrap(), after_first_run);
}

#[test]
fn migrated_saved_targets_join_and_history_survives_resume() {
    const FIVE: &str = "-1 -2 3 4 -3 2 -5 1 5 -4\t---++\t0 7 8";
    let variants = reducible_six_crossing_variants(FIVE, 3);
    let rows = [
        (variants[0].as_str(), "unresolved"),
        (variants[1].as_str(), "unresolved"),
        (variants[2].as_str(), "unresolved"),
    ];
    let case = Case::new(&rows);
    case.write_separations(&[]);
    write_old_checkpoint(
        &case,
        &[
            (variants[0].as_str(), "unresolved", variants[2].as_str()),
            (variants[1].as_str(), "unresolved", ""),
            (variants[2].as_str(), "unresolved", ""),
        ],
    );
    run_ok(case.run(&["--max-rounds", "0"]));
    let classes = case.outputs(".consolidation.tsv");
    assert!(classes.contains("member_rows\trepresentative_anchor_row"));
    assert!(
        classes.lines().any(|line| line.contains("\t1,3\t")),
        "{classes}"
    );
    let diagnostics = case.outputs(".diagnostics.tsv");
    assert!(diagnostics.contains("consolidated_target_history_v1="));
    let before_resume = fs::read(&case.checkpoint).unwrap();
    let report_before_resume =
        fs::read(format!("{}.consolidation.tsv", case.output.display())).unwrap();
    let diagnostics_before_resume =
        fs::read(format!("{}.diagnostics.tsv", case.output.display())).unwrap();
    run_ok(case.run(&["--resume", "--max-rounds", "0"]));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before_resume);
    assert_eq!(
        fs::read(format!("{}.consolidation.tsv", case.output.display())).unwrap(),
        report_before_resume
    );
    assert_eq!(
        fs::read(format!("{}.diagnostics.tsv", case.output.display())).unwrap(),
        diagnostics_before_resume
    );
    assert!(case
        .outputs(".diagnostics.tsv")
        .contains("consolidated_target_history_v1="));
}

#[test]
fn malformed_target_history_fails_closed_without_checkpoint_mutation() {
    let rows = [(A, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[]);
    let malformed = "consolidated_target_history_v1=6e6f742d612d67617573732d636f6465";
    write_old_checkpoint_diagnostics(&case, &[(A, "unresolved", "")], &[malformed]);
    let before = fs::read(&case.checkpoint).unwrap();
    let output = case.run(&["--max-rounds", "0"]);
    assert!(!output.status.success());
    assert!(String::from_utf8_lossy(&output.stderr).contains("target-history"));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before);
}

#[test]
fn copied_checkpoint_attaches_known_primes_and_pins_the_sidecar_across_resume() {
    const KNOWN: &str = "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9";
    let rows = [(KNOWN, "unresolved")];
    let case = Case::new(&rows);
    case.write_separations(&[]);
    let initial_cp = case.dir.join("initial.checkpoint");
    let initial_output = case.dir.join("initial.tsv");
    run_ok(run_classifier(&case, &initial_cp, &initial_output, &[]));
    let before = fs::read(&initial_cp).unwrap();
    let branch_cp = case.dir.join("branch.checkpoint");
    let branch_output = case.dir.join("branch.tsv");
    fs::copy(&initial_cp, &branch_cp).unwrap();

    let sidecar = case.dir.join("known-primes.tsv");
    let sidecar_bytes = write_known_prime_sidecar(&sidecar, "fixture-6_1", KNOWN);
    run_ok(run_classifier(
        &case,
        &branch_cp,
        &branch_output,
        &[
            "--resume",
            "--known-primes",
            sidecar.to_str().unwrap(),
            "--attach-known-primes",
        ],
    ));
    assert_eq!(
        fs::read(format!("{}.pre_known_primes_import", branch_cp.display())).unwrap(),
        before
    );
    let (round, stable, statuses, targets, settings) = checkpoint_fields(&branch_cp);
    assert_eq!((round, stable), (0, 0));
    assert_eq!(statuses, ["prime"]);
    assert_eq!(targets, [""]);
    assert!(settings.contains(&sidecar_bytes));
    let diagnostics = fs::read_to_string(format!("{}.diagnostics.tsv", branch_output.display())).unwrap();
    assert!(diagnostics.contains("known_prime_catalog_entry=fixture-6_1"));
    let after_attach = fs::read(&branch_cp).unwrap();

    run_ok(run_classifier(
        &case,
        &branch_cp,
        &branch_output,
        &["--resume", "--known-primes", sidecar.to_str().unwrap()],
    ));
    assert_eq!(checkpoint_fields(&branch_cp).2, ["prime"]);
    let mut changed = sidecar_bytes.clone();
    changed.pop();
    fs::write(&sidecar, changed).unwrap();
    let rejected = run_classifier(
        &case,
        &branch_cp,
        &branch_output,
        &["--resume", "--known-primes", sidecar.to_str().unwrap()],
    );
    assert!(!rejected.status.success());
    assert!(String::from_utf8_lossy(&rejected.stderr).contains("pinned sidecar bytes differ"));
    assert_eq!(fs::read(&branch_cp).unwrap(), after_attach);
}

fn reducible_six_crossing_variants(base: &str, count: usize) -> Vec<String> {
    use knotoid::{
        add_r1, build_pd, regions, search_r1, search_random, GaussCode, Rng, SearchOutcome,
    };
    let gc = GaussCode::parse(base);
    let regs = regions(&build_pd(&gc));
    let mut variants = Vec::new();
    for split in 0..gc.crossings.len() as i32 {
        for orientation in [-1, 1] {
            for sign in [-1, 1] {
                for over in [0, 1] {
                    let candidate = add_r1(&gc, &regs, (split, orientation), sign, over);
                    let candidate_text = candidate.format();
                    if variants.contains(&candidate_text) {
                        continue;
                    }
                    let candidate_regions = regions(&build_pd(&candidate));
                    if search_r1(&candidate, &candidate_regions).is_empty() {
                        continue;
                    }
                    let mut rng = Rng::new(7);
                    if let SearchOutcome::Reduced { target } =
                        search_random(&candidate, 6, 0, &mut rng, true, None).outcome
                    {
                        if target.signs.len() == 5 {
                            variants.push(candidate_text);
                            if variants.len() == count {
                                return variants;
                            }
                        }
                    }
                }
            }
        }
    }
    assert!(
        variants.len() >= count,
        "could not construct enough six-crossing R1 extensions"
    );
    variants
}

#[test]
fn certified_composite_survives_resume_and_pins_factor_bytes() {
    let factor_path = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/composite_factors.tsv");
    let factor_bytes = fs::read_to_string(&factor_path).unwrap();
    let cases: Vec<_> = include_str!("fixtures/composite_cases.tsv").lines().skip(1).next().unwrap().split('\t').collect();
    let composite_code = format!("{}\t{}\t{}", cases[3], cases[4], cases[5]);
    let input_rows = [(composite_code.as_str(), "unresolved")];
    let case = Case::new(&input_rows);
    let input = fs::read_to_string(&case.input).unwrap();
    case.write_minimality(&input_rows, &input, &[0]);
    case.write_separations(&[]);
    run_ok(run_classifier(&case, &case.checkpoint, &case.output, &["--factor-invariants", factor_path.to_str().unwrap()]));
    let classes = case.outputs(".consolidation.tsv");
    assert!(classes.contains("\tcomposite\t"), "{classes}");
    let diagnostics = case.outputs(".diagnostics.tsv");
    assert!(diagnostics.contains("certified_composite_v2=positive"));
    assert!(diagnostics.contains("composite_witness="));
    let before = fs::read(&case.checkpoint).unwrap();
    run_ok(case.run(&["--resume", "--max-rounds", "2", "--factor-invariants", factor_path.to_str().unwrap()]));
    assert!(case.outputs(".consolidation.tsv").contains("\tcomposite\t"));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before);
    let changed_path = case.dir.join("changed-factor-data.tsv");
    let changed_bytes = factor_bytes.replacen("cc7f848c8eb04efc39326e0c440fa3e64cfd361db917be15e3cae94d483a0e25", "dd7f848c8eb04efc39326e0c440fa3e64cfd361db917be15e3cae94d483a0e25", 1);
    fs::write(&changed_path, &changed_bytes).unwrap();
    let rejected = case.run(&["--resume", "--max-rounds", "2", "--factor-invariants", changed_path.to_str().unwrap()]);
    assert!(!rejected.status.success());
    assert!(String::from_utf8_lossy(&rejected.stderr).contains("pinned sidecar bytes differ"));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), before);
}

#[test]
fn off_inventory_saved_six_crossing_target_reopens_old_singleton() {
    const FIVE: &str = "-1 -2 3 4 -3 2 -5 1 5 -4\t---++\t0 7 8";
    let variants = reducible_six_crossing_variants(FIVE, 2);
    let rows = [(A, "unresolved"), (variants[0].as_str(), "reduced")];
    let case = Case::new(&rows);
    let input = fs::read_to_string(&case.input).unwrap();
    case.write_minimality(&rows, &input, &[0, 0]);
    case.write_separations(&[]);
    let minimality_bytes = fs::read_to_string(&case.minimality).unwrap();
    let separations_bytes = fs::read_to_string(&case.separations).unwrap();
    let old_settings = format!(
        "{}\nminimality-sidecar-v1-bytes={}\n{}\nseparations-sidecar-v1-bytes={}\n{}",
        CURRENT_SETTINGS, minimality_bytes.len(), minimality_bytes, separations_bytes.len(), separations_bytes
    );
    write_old_checkpoint_with_settings(
        &case,
        &[
            (A, "minimal_singleton", ""),
            (variants[0].as_str(), "reduced", variants[1].as_str()),
        ],
        &["stale_singleton_status", "old reduction"],
        &old_settings,
    );
    run_ok(case.run(&["--max-rounds", "0"]));
    let table = case.outputs(".consolidation.tsv");
    assert!(table.contains("#classes=2; source_rows=2"), "{table}");
    assert!(!table.contains("\tminimal_singleton\t"), "{table}");
    assert_eq!(case.outputs("").matches("\tcandidate_prime\n").count(), 2);
    let checkpoint = fs::read(&case.checkpoint).unwrap();
    run_ok(case.run(&["--resume", "--max-rounds", "0"]));
    assert_eq!(fs::read(&case.checkpoint).unwrap(), checkpoint);
    assert_eq!(case.outputs(".consolidation.tsv"), table);
    assert_eq!(case.outputs("").matches("\tcandidate_prime\n").count(), 2);
}
