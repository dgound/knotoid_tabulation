use std::{
    fs,
    path::PathBuf,
    process::{Command, Output},
    sync::atomic::{AtomicUsize, Ordering},
};

static NEXT: AtomicUsize = AtomicUsize::new(0);

struct Case {
    dir: PathBuf,
    input: PathBuf,
    output: PathBuf,
    checkpoint: PathBuf,
    minimality: PathBuf,
}

impl Case {
    fn new(rows: &[(&str, &str)], minima: Option<&[usize]>, orbit: &str) -> Self {
        let dir = std::env::temp_dir().join(format!(
            "knotoid-unified-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&dir).unwrap();
        let input = dir.join("input.tsv");
        let mut contents = String::new();
        for (code, partition) in rows {
            let fields: Vec<_> = code.split('\t').collect();
            assert_eq!(fields.len(), 3);
            contents.push_str(&format!(
                "{}\t{}\t{}\t{}\tcandidate_prime\n",
                fields[0], fields[1], fields[2], partition
            ));
        }
        fs::write(&input, contents).unwrap();
        let case = Self {
            input,
            output: dir.join("output.tsv"),
            checkpoint: dir.join("state.bin"),
            minimality: dir.join("minimality.tsv"),
            dir,
        };
        if let Some(minima) = minima {
            assert_eq!(rows.len(), minima.len());
            let input_text = fs::read_to_string(&case.input).unwrap();
            let mut text = format!(
                "# schema=knotoid-minimality-v1\n# lower_max_crossings=5\n# symmetry_images=8\n# polynomial_key=knotoid-laurent-exact-v1\n# polynomial_engine=knotoID_cpp-frontier-exact-v1\n# reference_id={}\nrow\tgauss_code\tcrossing_signs\texterior_arcs\tpartition\torbit_key\tminimum_crossings\n",
                "ab".repeat(32)
            );
            for (i, ((code, partition), minimum)) in rows.iter().zip(minima).enumerate() {
                let fields: Vec<_> = code.split('\t').collect();
                text.push_str(&format!(
                    "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                    i + 1,
                    fields[0],
                    fields[1],
                    fields[2],
                    partition,
                    orbit,
                    minimum
                ));
            }
            assert_eq!(input_text.lines().count(), rows.len());
            fs::write(&case.minimality, text).unwrap();
        }
        case
    }

    fn run(&self, command: &str, first: &str, second: &str, extra: &[&str]) -> Output {
        let mut args = vec![
            command.to_owned(),
            self.input.to_string_lossy().into_owned(),
            first.to_owned(),
            second.to_owned(),
        ];
        if command == "classify" {
            args.push("17".to_owned());
        }
        args.extend([
            "--checkpoint".to_owned(),
            self.checkpoint.to_string_lossy().into_owned(),
            "--output".to_owned(),
            self.output.to_string_lossy().into_owned(),
            "--affine-max-size".to_owned(),
            "0".to_owned(),
        ]);
        if self.minimality.exists() {
            args.push("--minimality".into());
            args.push(self.minimality.to_string_lossy().into_owned());
        }
        args.extend(extra.iter().map(|x| (*x).to_owned()));
        Command::new(env!("CARGO_BIN_EXE_knotoid"))
            .args(args)
            .output()
            .unwrap()
    }

    fn report(&self, suffix: &str) -> String {
        fs::read_to_string(format!("{}{}", self.output.display(), suffix)).unwrap()
    }
}

impl Drop for Case {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

fn run_ok(output: Output) -> String {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    String::from_utf8_lossy(&output.stderr).into_owned()
}

const EMPTY: &str = "\t\t0";
const ONE: &str = "-1 1\t-\t1";
const R1: &str = "-1 1\t-\t0 1 2";

#[test]
fn mixed_empty_and_one_crossing_reduce_to_one_smallest_component() {
    let rows = [(R1, "p"), (EMPTY, "p")];
    let case = Case::new(&rows, None, "");
    run_ok(case.run("classifydet", "0", "100", &["--max-rounds", "1"]));
    let report = case.report(".consolidation.tsv");
    assert!(report.contains("#classes=1; source_rows=2"), "{report}");
    assert!(
        report.contains("\t1,2\t2\tcomponent_source\tempty_diagram\t"),
        "{report}"
    );
    let table = case.report("");
    assert_eq!(table.matches("\tnot_prime\n").count(), 2, "{table}");
    assert!(report.contains("\tnot_prime\t0\t"), "{report}");
}

#[test]
fn consolidate_targets_flag_is_an_alias_for_unified_classification() {
    let rows = [(R1, "p"), (EMPTY, "p")];
    let plain = Case::new(&rows, None, "");
    let alias = Case::new(&rows, None, "");
    run_ok(plain.run("classify", "0", "1", &["--max-rounds", "0"]));
    run_ok(alias.run(
        "classify",
        "0",
        "1",
        &["--max-rounds", "0", "--consolidate-targets"],
    ));
    assert_eq!(
        plain.report(".consolidation.tsv"),
        alias.report(".consolidation.tsv")
    );
    assert_eq!(plain.report(""), alias.report(""));
}

#[test]
fn crossing_free_component_is_never_promoted_or_searched() {
    for extra in [
        vec!["--max-rounds", "2"],
        vec!["--max-rounds", "2", "--complete-through", "1"],
    ] {
        let case = Case::new(&[(EMPTY, "p")], Some(&[0]), &"cd".repeat(32));
        let stderr = run_ok(case.run("classify", "10", "1", &extra));
        assert!(stderr.contains("completed_rounds=0"), "{stderr}");
        assert!(case.report("").ends_with("\tnot_prime\n"));
        assert!(case
            .report(".consolidation.tsv")
            .contains("\tnot_prime\t0\t"));
    }
}

#[test]
fn complete_inventory_promotes_nontrivial_singleton_without_search() {
    let case = Case::new(&[(ONE, "p")], Some(&[0]), &"cd".repeat(32));
    let stderr = run_ok(case.run(
        "classify",
        "0",
        "1",
        &["--max-rounds", "0", "--complete-through", "1"],
    ));
    assert!(stderr.contains("completed_rounds=0"), "{stderr}");
    assert!(case.report("").ends_with("\tprime\n"));
    assert!(case
        .report(".diagnostics.tsv")
        .contains("class_status=minimal_singleton"));
    assert!(case.report(".consolidation.tsv").contains("\tprime\t0\t"));
}

#[test]
fn incomplete_nontrivial_singleton_remains_candidate_prime() {
    let case = Case::new(&[(ONE, "p")], Some(&[0]), &"cd".repeat(32));
    run_ok(case.run("classify", "0", "1", &["--max-rounds", "0"]));
    assert!(case.report("").ends_with("\tcandidate_prime\n"));
}

#[test]
fn equal_invariant_noncomposite_six_crossing_candidates_stay_distinct() {
    const SIX_A: &str = "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9";
    const SIX_B: &str = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6";
    let rows = [(SIX_A, "p"), (SIX_B, "p")];
    let case = Case::new(&rows, Some(&[6, 6]), &"cd".repeat(32));
    run_ok(case.run("classify", "0", "6", &["--max-rounds", "0"]));
    let report = case.report(".consolidation.tsv");
    assert!(report.contains("#classes=2; source_rows=2"), "{report}");
    assert!(report.contains("\tcandidate_prime\t6\t"), "{report}");
    assert!(report.contains("\t1\t"), "{report}");
    assert_eq!(case.report("").matches("\tcandidate_prime\n").count(), 2);
}
