use std::{
    fs,
    path::PathBuf,
    process::Command,
    sync::atomic::{AtomicU64, Ordering},
};

static NEXT: AtomicU64 = AtomicU64::new(0);

struct Case {
    dir: PathBuf,
    input: PathBuf,
}
impl Case {
    fn new(text: &str) -> Self {
        let dir = std::env::temp_dir().join(format!(
            "gauss-rules-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&dir).unwrap();
        let input = dir.join("input.tsv");
        fs::write(&input, text).unwrap();
        Self { dir, input }
    }
    fn run(&self, args: &[&str]) -> std::process::Output {
        Command::new(env!("CARGO_BIN_EXE_gauss_rules"))
            .arg(&self.input)
            .args(args)
            .output()
            .unwrap()
    }
}
impl Drop for Case {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.dir);
    }
}

#[test]
fn emits_independently_replayable_single_r1_trace_in_both_scopes() {
    let c = Case::new("-1 1\t-\t0 1 2\tmetadata\n");
    for scope in ["core4", "core8"] {
        let out = c.run(&["--budget", "64", "--involution", scope]);
        assert!(
            out.status.success(),
            "{}",
            String::from_utf8_lossy(&out.stderr)
        );
        let s = String::from_utf8(out.stdout).unwrap();
        assert!(s.contains("\"schema\":\"gauss-move-trace-v1\""));
        assert!(s.contains("\"result\":\"reduction_found\""));
        assert!(s.contains("\"template\":\"remove_r1\""));
        assert!(s.contains("\"kind\":\"remove_r1\""));
        assert!(s.contains(&format!("\"symmetry_scope\":\"{scope}\"")));
    }
}

#[test]
fn validates_exterior_face_instead_of_assuming_two_arc_endpoints() {
    let valid = Case::new("-1 1\t-\t0 1 2\n");
    let out = valid.run(&["--budget", "0"]);
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    assert!(String::from_utf8_lossy(&out.stdout).contains("gauss-move-trace-v1"));

    let invalid = Case::new("-1 1\t-\t0 0\n");
    let out = invalid.run(&["--budget", "64"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("duplicates"));
}

#[test]
fn refuses_output_alias_before_truncating_input() {
    let c = Case::new("-1 1\t-\t0 1 2\n");
    let before = fs::read(&c.input).unwrap();
    let out = c.run(&["--output", c.input.to_str().unwrap()]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("aliases input"));
    assert_eq!(fs::read(&c.input).unwrap(), before);
}

#[test]
fn malformed_gc3_is_rejected_before_search() {
    let c = Case::new("1 1\t+\t0 1 2\n");
    let out = c.run(&["--budget", "64"]);
    assert!(!out.status.success());
    assert!(String::from_utf8_lossy(&out.stderr).contains("once over and once under"));
}
