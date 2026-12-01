use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::time::{SystemTime, UNIX_EPOCH};

fn temp_dir(label: &str) -> PathBuf {
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let path = std::env::temp_dir().join(format!(
        "gauss-connect-{label}-{}-{nonce}",
        std::process::id()
    ));
    fs::create_dir(&path).unwrap();
    path
}

fn run(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_gauss_connect"))
        .args(args)
        .output()
        .unwrap()
}

fn write_job(path: &Path, row: &str) {
    fs::write(path, format!("{row}\n")).unwrap();
}

#[test]
fn spherical_short_connection_and_planar_legacy_certificate() {
    let dir = temp_dir("cert");
    let sphere_jobs = dir.join("sphere.tsv");
    let sphere_cert = dir.join("sphere.cert");
    let sphere_cp = dir.join("sphere.checkpoint");
    write_job(&sphere_jobs, "ri\t-1 1|-|1\t||0");
    let search = run(&[
        "--sphere",
        sphere_jobs.to_str().unwrap(),
        "ri",
        "1",
        "100",
        sphere_cp.to_str().unwrap(),
        sphere_cert.to_str().unwrap(),
    ]);
    assert!(
        search.status.success(),
        "{}",
        String::from_utf8_lossy(&search.stderr)
    );
    let cert = fs::read_to_string(&sphere_cert).unwrap();
    assert!(cert.starts_with("connected-sphere-v1\tri\t"));
    assert!(cert.lines().next().unwrap().ends_with("\tsphere-v1"));
    let verify = run(&[
        "--verify",
        "--sphere",
        sphere_jobs.to_str().unwrap(),
        "ri",
        sphere_cert.to_str().unwrap(),
    ]);
    assert!(
        verify.status.success(),
        "{}",
        String::from_utf8_lossy(&verify.stderr)
    );
    assert!(String::from_utf8_lossy(&verify.stdout).starts_with("verified-sphere-v1\tri\t"));

    let wrong_mode = run(&[
        "--verify",
        sphere_jobs.to_str().unwrap(),
        "ri",
        sphere_cert.to_str().unwrap(),
    ]);
    assert!(!wrong_mode.status.success());

    let plane_jobs = dir.join("plane.tsv");
    let plane_cert = dir.join("plane.cert");
    write_job(&plane_jobs, "same\t||0\t||0");
    let planar = run(&[
        plane_jobs.to_str().unwrap(),
        "same",
        "0",
        "2",
        dir.join("plane.checkpoint").to_str().unwrap(),
        plane_cert.to_str().unwrap(),
    ]);
    assert!(
        planar.status.success(),
        "{}",
        String::from_utf8_lossy(&planar.stderr)
    );
    assert!(fs::read_to_string(&plane_cert)
        .unwrap()
        .starts_with("connected\tsame\t"));
    let plane_verify = run(&[
        "--verify",
        plane_jobs.to_str().unwrap(),
        "same",
        plane_cert.to_str().unwrap(),
    ]);
    assert!(plane_verify.status.success());
    let wrong_mode = run(&[
        "--verify",
        "--sphere",
        plane_jobs.to_str().unwrap(),
        "same",
        plane_cert.to_str().unwrap(),
    ]);
    assert!(!wrong_mode.status.success());
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn spherical_and_planar_checkpoints_reject_cross_mode_resume() {
    let dir = temp_dir("resume");
    let jobs = dir.join("jobs.tsv");
    write_job(&jobs, "ri\t-1 1|-|1\t||0");
    let sphere_cp = dir.join("sphere.checkpoint");
    let sphere_out = dir.join("sphere.out");
    let sphere = run(&[
        "--sphere",
        jobs.to_str().unwrap(),
        "ri",
        "1",
        "2",
        sphere_cp.to_str().unwrap(),
        sphere_out.to_str().unwrap(),
    ]);
    assert!(sphere.status.success());
    assert!(fs::read_to_string(&sphere_cp)
        .unwrap()
        .starts_with("GCS6\tsphere-v1-all8-depth64-r3-seed0\t"));
    let plane_resume = run(&[
        jobs.to_str().unwrap(),
        "ri",
        "1",
        "2",
        sphere_cp.to_str().unwrap(),
        sphere_out.to_str().unwrap(),
        "--resume",
    ]);
    assert!(!plane_resume.status.success());
    assert!(String::from_utf8_lossy(&plane_resume.stderr).contains("checkpoint topology mismatch"));

    let plane_cp = dir.join("plane.checkpoint");
    let plane_out = dir.join("plane.out");
    let plane = run(&[
        jobs.to_str().unwrap(),
        "ri",
        "1",
        "2",
        plane_cp.to_str().unwrap(),
        plane_out.to_str().unwrap(),
    ]);
    assert!(plane.status.success());
    assert!(fs::read_to_string(&plane_cp)
        .unwrap()
        .starts_with("GCS5\tall8-depth64-r3-seed0\t"));
    let sphere_resume = run(&[
        "--sphere",
        jobs.to_str().unwrap(),
        "ri",
        "1",
        "2",
        plane_cp.to_str().unwrap(),
        plane_out.to_str().unwrap(),
        "--resume",
    ]);
    assert!(!sphere_resume.status.success());
    assert!(String::from_utf8_lossy(&sphere_resume.stderr).contains("checkpoint topology mismatch"));
    fs::remove_dir_all(dir).unwrap();
}
