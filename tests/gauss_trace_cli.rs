use std::{
    fs,
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicU64, Ordering},
};

static NEXT: AtomicU64 = AtomicU64::new(0);

struct TempCase {
    dir: PathBuf,
    input: PathBuf,
}
impl TempCase {
    fn new(lines: &str) -> Self {
        let dir = std::env::temp_dir().join(format!(
            "gauss-trace-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&dir).unwrap();
        let input = dir.join("input.tsv");
        fs::write(&input, lines).unwrap();
        Self { dir, input }
    }
    fn run(&self, args: &[&str]) -> String {
        let out = Command::new(env!("CARGO_BIN_EXE_gauss_trace"))
            .arg(&self.input)
            .args(args)
            .output()
            .unwrap();
        assert!(
            out.status.success(),
            "{}",
            String::from_utf8_lossy(&out.stderr)
        );
        String::from_utf8(out.stdout).unwrap()
    }
}
impl Drop for TempCase {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

#[test]
fn interior_r1_reduction_has_replayable_move_and_outside_r1_is_forbidden() {
    let c = TempCase::new("-1 1\t-\t0 1 2\tp\tcandidate\n-1 1\t-\t1\tp\tcandidate\n");
    let out = c.run(&["0", "100", "--crossing-decrease"]);
    let rows: Vec<_> = out.lines().collect();
    assert_eq!(rows.len(), 2);
    assert!(rows[0].contains("\"result\":\"reduction_found\""));
    assert!(rows[0].contains("\"kind\":\"remove_r1\""));
    assert!(rows[0].contains("\"label\":-1"));
    assert!(rows[1].contains("\"result\":\"bounded_search_exhausted\""));
    assert!(rows[1].contains("\"steps\":[]"));
}

#[test]
fn triangle_then_r2_reduction_emits_compound_path() {
    let gc = "-1 -2 -3 1 4 3 5 -5 2 -4\t--++-\t7\tp\tcandidate\n";
    let c = TempCase::new(gc);
    let out = c.run(&["0", "30000", "--max-depth", "6", "--crossing-decrease"]);
    assert!(out.contains("\"result\":\"reduction_found\""));
    assert!(out.contains("\"kind\":\"r3\""));
    assert!(out.contains("\"kind\":\"remove_r2\""));
    assert!(out.find("\"kind\":\"r3\"").unwrap() < out.find("\"kind\":\"remove_r2\"").unwrap());
}

#[test]
fn malformed_or_nonplanar_input_is_rejected_before_search() {
    let c = TempCase::new("-1 1\t-\t0 0\tp\tcandidate\n");
    let out = Command::new(env!("CARGO_BIN_EXE_gauss_trace"))
        .arg(&c.input)
        .args(["0", "100"])
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("duplicates"));
}

#[test]
fn output_cannot_truncate_the_input_file() {
    let line = "-1 1\t-\t0 1 2\tp\tcandidate\n";
    let c = TempCase::new(line);
    let before = fs::read(&c.input).unwrap();
    let out = Command::new(env!("CARGO_BIN_EXE_gauss_trace"))
        .arg(&c.input)
        .args(["0", "100", "--output"])
        .arg(&c.input)
        .output()
        .unwrap();
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("aliases the input"));
    assert_eq!(fs::read(&c.input).unwrap(), before);
}

#[test]
fn oriented_default_does_not_apply_reversal_as_a_move() {
    let gc = "-1 2 -3 1 4 -5 -2 3 5 -4\t+++--\t0 3 4 5 8 10\tp\tcandidate\n";
    let c = TempCase::new(gc);
    let oriented = c.run(&["0", "5000"]);
    let unoriented = c.run(&["0", "5000", "--involution"]);
    assert!(oriented.contains("\"kind\":\"r3\""));
    assert!(oriented.contains("\"transform\":\"identity\""));
    assert!(unoriented.contains("\"target\":{\"transform\":\"change_sign\""));
    assert!(unoriented.contains("\"steps\":[]"));
}

#[test]
fn seeded_random_trace_matches_core_search_and_records_full_path() {
    let gc = "-1 -2 -3 1 4 3 5 -5 2 -4\t--++-\t7\tp\tcandidate\n";
    let c = TempCase::new(gc);
    let out = c.run(&[
        "0",
        "100",
        "--random-seed",
        "1",
        "--cap",
        "7",
        "--depth",
        "100",
        "--involution",
    ]);
    assert!(out.contains("\"result\":\"reduction_found\""));
    assert!(out.contains("\"nodes\":10"));
    assert!(out.contains("\"max_nodes\":10"));
    assert!(out.contains("\"max_depth\":107"));
    assert!(out.contains("\"random_seed\":1"));
    assert!(out.contains("\"classifier_involution_option\":true"));
    assert!(out.contains("\"kind\":\"r3\""));
}

#[test]
fn round_scan_uses_classifier_seed_arithmetic_and_source_row_index() {
    let c = TempCase::new("-1 1\t-\t0 1 2\tp\tcandidate\n");
    let out = c.run(&[
        "0",
        "100",
        "--find-round-start",
        "0",
        "--find-round-end",
        "0",
        "--row-index",
        "17",
        "--base-seed",
        "242",
        "--cap",
        "1",
        "--depth",
        "2",
        "--involution",
    ]);
    assert!(out.contains("\"random_seed\":259"));
    assert!(out.contains("\"round\":0"));
    assert!(out.contains("\"row_index\":17"));
}
