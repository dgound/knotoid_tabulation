use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicU64, Ordering},
};
static NEXT: AtomicU64 = AtomicU64::new(0);
struct Case {
    dir: PathBuf,
    input: PathBuf,
    out: PathBuf,
    cp: PathBuf,
    minimality: PathBuf,
}
impl Case {
    fn new(text: &str) -> Self {
        let dir = std::env::temp_dir().join(format!(
            "knotoid-cli-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&dir).unwrap();
        let input = dir.join("input.tsv");
        fs::write(&input, text).unwrap();
        Self {
            input,
            out: dir.join("output.tsv"),
            cp: dir.join("state.bin"),
            minimality: dir.join("minimality.tsv"),
            dir,
        }
    }
    fn run(&self, extra: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args([
                "classify",
                self.input.to_str().unwrap(),
                "0",
                "5",
                "7",
                "--checkpoint",
                self.cp.to_str().unwrap(),
                "--output",
                self.out.to_str().unwrap(),
            ])
            .args(extra)
            .output()
            .unwrap()
    }
    fn run_custom(&self, first: &str, crossings: &str, extra: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args([
                "classify",
                self.input.to_str().unwrap(),
                first,
                crossings,
                "7",
                "--checkpoint",
                self.cp.to_str().unwrap(),
                "--output",
                self.out.to_str().unwrap(),
            ])
            .args(extra)
            .output()
            .unwrap()
    }
    fn run_det_custom(&self, extra_nodes: &str, nodes: &str, extra: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args([
                "classifydet",
                self.input.to_str().unwrap(),
                extra_nodes,
                nodes,
                "inv",
                "--checkpoint",
                self.cp.to_str().unwrap(),
                "--output",
                self.out.to_str().unwrap(),
            ])
            .args(extra)
            .output()
            .unwrap()
    }
    fn read(&self, suffix: &str) -> String {
        fs::read_to_string(format!("{}{suffix}", self.out.display())).unwrap()
    }
}
impl Drop for Case {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}
fn ok(o: Output) -> String {
    assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
    String::from_utf8(o.stderr).unwrap()
}
const R1: &str = "-1 1\t-\t0 1 2\tp\tcandidate_prime\n";
const FIVE: &str = "-1 -2 3 4 -3 2 -5 1 5 -4\t---++\t0 7 8\tp\tcandidate_prime\n";
const SIX: &str = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6\tp\tcandidate_prime\n";

fn sidecar(input: &str, keys: &[&str], minima: &[usize]) -> String {
    let mut out = format!(
        "# schema=knotoid-minimality-v1\n# lower_max_crossings=5\n# symmetry_images=8\n# polynomial_key=knotoid-laurent-exact-v1\n# polynomial_engine=knotoID_cpp-frontier-exact-v1\n# reference_id={}\nrow\tgauss_code\tcrossing_signs\texterior_arcs\tpartition\torbit_key\tminimum_crossings\n",
        "ab".repeat(32)
    );
    for (i, line) in input.lines().enumerate() {
        let c: Vec<_> = line.split('\t').collect();
        let partition = if c.len() == 6 {
            format!("{}|{}", c[3], c[4])
        } else {
            c[3].to_owned()
        };
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            i + 1,
            c[0],
            c[1],
            c[2],
            partition,
            keys[i],
            minima[i]
        ));
    }
    out
}

fn write_sidecar(c: &Case, text: &str) {
    fs::write(&c.minimality, text).unwrap();
}
#[test]
fn input_unchanged_and_no_singleton_promotion() {
    let c = Case::new(FIVE);
    ok(c.run(&["--max-rounds", "1"]));
    assert_eq!(fs::read_to_string(&c.input).unwrap(), FIVE);
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    assert!(c
        .read(".diagnostics.tsv")
        .contains("random_budget_exhausted"));
}
#[test]
fn roundtrip_resume_matches_uninterrupted() {
    let split = Case::new(FIVE);
    let full = Case::new(FIVE);
    ok(split.run(&["--max-rounds", "1"]));
    let msg = ok(split.run(&["--resume", "--max-rounds", "2"]));
    assert!(msg.contains("completed_rounds=2"));
    ok(full.run(&["--max-rounds", "2"]));
    assert_eq!(split.read(""), full.read(""));
    assert_eq!(
        split.read(".diagnostics.tsv"),
        full.read(".diagnostics.tsv")
    );
    assert_eq!(fs::read(&split.cp).unwrap(), fs::read(&full.cp).unwrap());
}
#[test]
fn altered_input_settings_and_truncated_checkpoints_rejected() {
    let c = Case::new(FIVE);
    ok(c.run(&["--max-rounds", "0"]));
    let original = fs::read(&c.cp).unwrap();
    assert!(!c.run(&["--resume", "--involution"]).status.success());
    fs::write(&c.input, format!("{FIVE}{FIVE}")).unwrap();
    assert!(!c.run(&["--resume"]).status.success());
    fs::write(&c.input, FIVE).unwrap();
    fs::write(&c.cp, &original[..original.len() - 1]).unwrap();
    assert!(!c.run(&["--resume"]).status.success());
}
#[test]
fn malformed_input_unknown_options_and_path_collisions_rejected() {
    let bad = Case::new("only\tthree\tcolumns\n");
    assert!(!bad.run(&[]).status.success());
    let c = Case::new(FIVE);
    assert!(!c.run(&["--unknown-option"]).status.success());
    assert!(!c
        .run(&["--output", c.input.to_str().unwrap()])
        .status
        .success());
    assert_eq!(fs::read_to_string(&c.input).unwrap(), FIVE);
}
#[test]
fn time_and_stall_limits_report_unresolved() {
    let c = Case::new(FIVE);
    let msg = ok(c.run(&["--max-seconds", "0"]));
    assert!(msg.contains("Stopped: time_budget"));
    assert!(msg.contains("completed_rounds=0"));
    assert!(c.read(".diagnostics.tsv").contains("not_searched"));
    let d = Case::new(FIVE);
    let msg = ok(d.run(&["--max-rounds", "100", "--stall-rounds", "2"]));
    assert!(msg.contains("Stopped: stall_budget"));
    assert!(msg.contains("completed_rounds=2"));
}
#[test]
fn legacy_prime_is_unverified_and_flags_need_no_seed() {
    let c = Case::new(&FIVE.replace("candidate_prime", "prime"));
    let x = Command::new(env!("CARGO_BIN_EXE_knotoid"))
        .args([
            "classify",
            c.input.to_str().unwrap(),
            "0",
            "5",
            "--max-rounds=0",
            "--checkpoint",
            c.cp.to_str().unwrap(),
            "--output",
            c.out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    ok(x);
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    assert!(c
        .read(".diagnostics.tsv")
        .contains("legacy_prime_not_recertified"));
}

#[test]
fn reports_use_four_public_labels_and_do_not_rewrite_checkpoint_on_resume() {
    let input = format!("{FIVE}\t\t0\tp\tprime\n\t\t0\tp\tcandidate_prime\n\t\t0\tp\tnot_prime\n\t\t0\tp\tcomposite\n\t\t0\tp\treverse\n");
    let c = Case::new(&input);
    ok(c.run(&["--max-rounds", "0"]));
    let table = c.read("");
    let labels: Vec<_> = table
        .lines()
        .map(|line| line.rsplit('\t').next().unwrap())
        .collect();
    assert_eq!(
        labels,
        [
            "candidate_prime",
            "not_prime",
            "not_prime",
            "not_prime",
            "not_prime",
            "not_prime"
        ]
    );
    assert!(labels.iter().all(|label| matches!(
        *label,
        "prime" | "candidate_prime" | "not_prime" | "composite"
    )));
    let checkpoint = fs::read(&c.cp).unwrap();
    ok(c.run(&["--resume", "--max-rounds", "0"]));
    assert_eq!(fs::read(&c.cp).unwrap(), checkpoint);
    assert_eq!(c.read(""), table);
}

#[test]
fn rules_only_reduces_deterministically_without_advancing_round() {
    let c = Case::new(R1);
    let msg = ok(c.run_custom("0", "5", &["--rules-budget", "20", "--rules-only"]));
    assert!(msg.contains("Stopped: rule_pass_finished; completed_rounds=0"));
    assert!(c.read("").ends_with("\tnot_prime\n"));
    let diagnostics = c.read(".diagnostics.tsv");
    assert!(diagnostics.contains("rules_reduction_found"));
    assert!(diagnostics.contains("applications="));
    assert!(diagnostics.contains("template=remove_r1"));
    assert!(diagnostics.contains("target_transform="));
    assert!(diagnostics.contains("applications=1"));
}

#[test]
fn rule_search_keeps_the_smallest_representative_after_reduction() {
    let positive_one_crossing = "1 -1\t+\t0 1 2\tp\tcandidate_prime\n";
    let c = Case::new(positive_one_crossing);
    let msg = ok(c.run_custom("0", "5", &["--rules-budget", "20", "--rules-only"]));
    assert!(msg.contains("completed_rounds=0"));
    let diagnostic = c.read(".diagnostics.tsv");
    assert!(diagnostic.contains("rules_reduction_found"));
    assert!(diagnostic.contains("template=remove_r1"));
    assert!(diagnostic.contains("applications=1"));
    assert!(diagnostic.contains("representative=empty_diagram"));
    assert!(c.read("").ends_with("\tnot_prime\n"));
}

#[test]
fn rules_bounded_miss_stays_unresolved_and_random_fallback_runs() {
    let c = Case::new(FIVE);
    let msg = ok(c.run_custom("0", "5", &["--rules-budget", "2", "--max-rounds", "1"]));
    assert!(msg.contains("completed_rounds=1"));
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    let diagnostics = c.read(".diagnostics.tsv");
    assert!(diagnostics.contains("random_budget_exhausted"));
}

#[test]
fn rules_settings_are_opt_in_and_resume_bound() {
    let default = Case::new(FIVE);
    ok(default.run(&["--max-rounds", "0"]));
    ok(default.run(&["--resume", "--max-rounds", "0"]));
    assert!(!default
        .run(&["--resume", "--max-rounds", "0", "--rules-budget", "3"])
        .status
        .success());

    let configured = Case::new(FIVE);
    ok(configured.run(&["--max-rounds", "0", "--rules-budget", "3"]));
    assert!(!configured
        .run(&["--resume", "--max-rounds", "0", "--rules-budget", "4"])
        .status
        .success());
    ok(configured.run(&["--resume", "--max-rounds", "0", "--rules-budget", "3"]));

    let stop_mode = Case::new(FIVE);
    let stopped = ok(stop_mode.run(&["--rules-budget", "2", "--rules-only", "--max-rounds", "0"]));
    assert!(stopped.contains("rule_pass_finished; completed_rounds=0"));
    let resumed = ok(stop_mode.run(&["--resume", "--rules-budget", "2", "--max-rounds", "1"]));
    assert!(resumed.contains("completed_rounds=1"));
}

#[test]
fn rules_only_requires_opt_in_and_rejects_deterministic_command() {
    let c = Case::new(FIVE);
    assert!(!c.run(&["--rules-only"]).status.success());
    let deterministic = Command::new(env!("CARGO_BIN_EXE_knotoid"))
        .args([
            "classifydet",
            c.input.to_str().unwrap(),
            "1",
            "10",
            "--rules-budget",
            "2",
            "--rules-only",
            "--checkpoint",
            c.cp.to_str().unwrap(),
            "--output",
            c.out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(!deterministic.status.success());
    let deterministic_budget = Command::new(env!("CARGO_BIN_EXE_knotoid"))
        .args([
            "classifydet",
            c.input.to_str().unwrap(),
            "1",
            "10",
            "--rules-budget",
            "2",
            "--checkpoint",
            c.cp.to_str().unwrap(),
            "--output",
            c.out.to_str().unwrap(),
        ])
        .output()
        .unwrap();
    assert!(!deterministic_budget.status.success());
}
#[test]
fn affine_separates_without_promoting_and_cache_survives_resume() {
    let c = Case::new(&format!("{SIX}{FIVE}"));
    ok(c.run_custom("0", "6", &["--max-rounds", "0", "--involution"]));
    let table = c.read(".affine.tsv");
    let rows: Vec<_> = table
        .lines()
        .skip(1)
        .map(|l| l.split('\t').collect::<Vec<_>>())
        .collect();
    assert_eq!(rows.len(), 2);
    assert_ne!(rows[0][2], rows[1][2]);
    assert_eq!(c.read("").matches("candidate_prime").count(), 2);
    ok(c.run_custom("0", "6", &["--resume", "--max-rounds", "0", "--involution"]));
    assert_eq!(c.read(".affine.tsv"), table);
}
#[test]
fn equal_affine_values_do_not_merge() {
    let second = FIVE.replace("\t0 7 8\t", "\t3 4 10\t");
    let c = Case::new(&format!("{FIVE}{second}"));
    ok(c.run_custom("0", "5", &["--max-rounds", "0", "--involution"]));
    assert!(c
        .read(".consolidation.tsv")
        .contains("#classes=2; source_rows=2"));
    assert_eq!(c.read("").matches("\tcandidate_prime\n").count(), 2);
    let t = c.read(".affine.tsv");
    let rows: Vec<_> = t
        .lines()
        .skip(1)
        .map(|l| l.split('\t').collect::<Vec<_>>())
        .collect();
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0][2], rows[1][2]);
}
#[test]
fn deterministic_budget_has_explicit_outcome() {
    let c = Case::new(FIVE);
    let x = Command::new(env!("CARGO_BIN_EXE_knotoid"))
        .args([
            "classifydet",
            c.input.to_str().unwrap(),
            "0",
            "0",
            "--checkpoint",
            c.cp.to_str().unwrap(),
            "--output",
            c.out.to_str().unwrap(),
            "--max-rounds",
            "10",
        ])
        .output()
        .unwrap();
    let msg = ok(x);
    assert!(msg.contains("completed_rounds=1"));
    assert!(c.read(".diagnostics.tsv").contains("node_budget_exceeded"));
    assert!(c.read("").contains("candidate_prime"));
}

#[test]
fn seeded_walk_resume_matches_uninterrupted() {
    let input = "-1 1\t-\t1\tp\tcandidate_prime\n";
    let split = Case::new(input);
    let full = Case::new(input);
    let run = |c: &Case, extra: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args([
                "classify",
                c.input.to_str().unwrap(),
                "15",
                "3",
                "123",
                "--checkpoint",
                c.cp.to_str().unwrap(),
                "--output",
                c.out.to_str().unwrap(),
            ])
            .args(extra)
            .output()
            .unwrap()
    };
    ok(run(&split, &["--max-rounds", "1"]));
    ok(run(&split, &["--max-rounds", "2", "--resume"]));
    ok(run(&full, &["--max-rounds", "2"]));
    assert_eq!(fs::read(&split.cp).unwrap(), fs::read(&full.cp).unwrap());
    assert!(split
        .read(".diagnostics.tsv")
        .contains("random_budget_exhausted"));
    assert!(!split.read(".diagnostics.tsv").contains("nodes=0"));
}

#[test]
fn certified_orbit_singleton_is_orthogonal_to_prime_status() {
    let c = Case::new(SIX);
    let cert = sidecar(SIX, &[&"11".repeat(32)], &[6]);
    write_sidecar(&c, &cert);
    ok(c.run_custom(
        "0",
        "6",
        &[
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    ));
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    assert!(c
        .read(".diagnostics.tsv")
        .contains("class_status=minimal_singleton"));
    assert!(c.read(".minimality.tsv").contains("certified_minimum_6"));
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
}

#[test]
fn lower_reference_match_remains_inconclusive() {
    let c = Case::new(SIX);
    let cert = sidecar(SIX, &[&"55".repeat(32)], &[0]);
    write_sidecar(&c, &cert);
    ok(c.run_custom(
        "0",
        "6",
        &[
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    ));
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    assert!(c
        .read(".minimality.tsv")
        .contains("reference_match_inconclusive"));
}

#[test]
fn checkpoint_pins_minimality_sidecar_bytes() {
    let c = Case::new(SIX);
    let original = sidecar(SIX, &[&"22".repeat(32)], &[6]);
    write_sidecar(&c, &original);
    ok(c.run_custom(
        "0",
        "6",
        &[
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    ));
    let checkpoint = fs::read(&c.cp).unwrap();
    ok(c.run_custom(
        "0",
        "6",
        &[
            "--resume",
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    ));
    assert!(c.read("").ends_with("\tcandidate_prime\n"));
    assert_eq!(fs::read(&c.cp).unwrap(), checkpoint);

    let changed = original.replacen(&"ab".repeat(32), &"cd".repeat(32), 1);
    write_sidecar(&c, &changed);
    let result = c.run_custom(
        "0",
        "6",
        &[
            "--resume",
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    );
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr)
        .contains("resume settings or pinned sidecar bytes differ"));
}

#[test]
fn attaching_minimality_cannot_bypass_rules_settings_mismatch() {
    let c = Case::new(SIX);
    ok(c.run_custom("0", "6", &["--max-rounds", "0", "--affine-max-size", "0"]));
    write_sidecar(&c, &sidecar(SIX, &[&"22".repeat(32)], &[6]));
    let resumed = c.run_custom(
        "0",
        "6",
        &[
            "--resume",
            "--max-rounds",
            "0",
            "--affine-max-size",
            "0",
            "--rules-budget",
            "3",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    );
    assert!(!resumed.status.success());
    assert!(String::from_utf8_lossy(&resumed.stderr)
        .contains("resume settings or pinned sidecar bytes differ"));
}

#[test]
fn canonical_orbit_group_prevents_raw_partition_singleton_stop() {
    const SIX_OTHER: &str = "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9\tp\tcandidate_prime\n";
    let second = SIX_OTHER.replace("\tp\tcandidate_prime", "\tq\tcandidate_prime");
    let input = format!("{SIX}{second}");
    let c = Case::new(&input);
    let key = "33".repeat(32);
    let cert = sidecar(&input, &[&key, &key], &[6, 6]);
    write_sidecar(&c, &cert);
    ok(c.run_custom(
        "0",
        "6",
        &[
            "--max-rounds",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    ));
    assert_eq!(c.read("").matches("\tcandidate_prime\n").count(), 2);
    assert!(!c.read("").contains("minimal_singleton"));
    assert_eq!(c.read(".affine.tsv").lines().skip(1).count(), 2);
}

#[test]
fn non_singleton_orbit_rows_keep_the_same_level_search() {
    const SIX_OTHER: &str = "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9\tp\tcandidate_prime\n";
    let second = SIX_OTHER.replace("\tp\tcandidate_prime", "\tq\tcandidate_prime");
    let input = format!("{SIX}{second}");
    let c = Case::new(&input);
    let key = "33".repeat(32);
    let cert = sidecar(&input, &[&key, &key], &[6, 6]);
    write_sidecar(&c, &cert);
    let result = c.run_det_custom(
        "0",
        "0",
        &[
            "--max-rounds",
            "1",
            "--affine-max-size",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    );
    ok(result);
    assert!(!c.read("").contains("minimal_singleton"));
    assert!(
        c.read(".diagnostics.tsv").contains("node_budget_exceeded")
            || c.read(".diagnostics.tsv").contains("reduction_found")
    );
}

#[test]
fn minimality_sidecar_rejects_input_binding_mismatch() {
    let c = Case::new(SIX);
    let mut cert = sidecar(SIX, &[&"44".repeat(32)], &[6]);
    cert = cert.replace("\t6\tp\t", "\t6\twrong-partition\t");
    write_sidecar(&c, &cert);
    let result = c.run_custom(
        "0",
        "6",
        &[
            "--max-rounds",
            "0",
            "--minimality",
            c.minimality.to_str().unwrap(),
        ],
    );
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("does not match input row"));
}
