use std::{
    fs,
    path::{Path, PathBuf},
    process::{Command, Output},
    sync::atomic::{AtomicUsize, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};

const IMPORTER: &str = env!("CARGO_BIN_EXE_import_spherical_connection_cert");
const VERIFIER: &str = env!("CARGO_BIN_EXE_gauss_connect");
static NEXT: AtomicUsize = AtomicUsize::new(0);

const JOB: &str = "ri";
const JOBS: &str = "ri\t-1,1|-|0,1,2\t||0\n";
const CERTIFICATE: &str = concat!(
    "connected-sphere-v1\tri\tidentity\t||0\t||0\t1\tsphere-v1\n",
    "step\tL\t0\t-1,1|-|0,1,2\tr1-:-1\t||0\n",
    "transform\tidentity\t||0\n",
);

#[derive(Clone, Debug, PartialEq, Eq)]
struct Rec {
    gc: String,
    partition: String,
    status: String,
    diagnostic: String,
    target: String,
    affine: String,
}

struct Temp(PathBuf);
impl Temp {
    fn new() -> Self {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let path = std::env::temp_dir().join(format!(
            "sphere-cert-import-{}-{nonce}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
    fn path(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }
}
impl Drop for Temp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn put(out: &mut Vec<u8>, value: &str) {
    out.extend_from_slice(&(value.len() as u64).to_le_bytes());
    out.extend_from_slice(value.as_bytes());
}

fn checkpoint_bytes(settings: &str, source_partition: &str, target_partition: &str) -> Vec<u8> {
    let records = [
        Rec {
            gc: "-1 1\t-\t0 1 2".into(),
            partition: source_partition.into(),
            status: "candidate_prime".into(),
            diagnostic: "status=candidate_prime; sphere_composite_witness_v1=keep-this".into(),
            target: String::new(),
            affine: "same-affine".into(),
        },
        Rec {
            gc: "empty_diagram".into(),
            partition: target_partition.into(),
            status: "not_prime".into(),
            diagnostic: "status=not_prime".into(),
            target: String::new(),
            affine: "same-affine".into(),
        },
    ];
    let mut out = b"KNOTOID_CHECKPOINT_V2".to_vec();
    put(&mut out, "pinned-input-bytes");
    put(&mut out, settings);
    out.extend_from_slice(&7u64.to_le_bytes());
    out.extend_from_slice(&3u64.to_le_bytes());
    out.extend_from_slice(&(records.len() as u64).to_le_bytes());
    for record in records {
        for field in [
            record.gc,
            record.partition,
            record.status,
            record.diagnostic,
            record.target,
            record.affine,
        ] {
            put(&mut out, &field);
        }
    }
    out
}

fn sha(path: &Path) -> String {
    let out = Command::new("shasum")
        .args(["-a", "256", "--"])
        .arg(path)
        .output()
        .unwrap();
    assert!(out.status.success());
    String::from_utf8(out.stdout)
        .unwrap()
        .split_whitespace()
        .next()
        .unwrap()
        .to_owned()
}

fn fixture(
    temp: &Temp,
    settings: &str,
    source_key: &str,
    target_key: &str,
    jobs_text: &str,
    cert: &str,
) -> [PathBuf; 4] {
    let checkpoint = temp.path("input.checkpoint");
    fs::write(
        &checkpoint,
        checkpoint_bytes(settings, source_key, target_key),
    )
    .unwrap();
    let jobs = temp.path("jobs.tsv");
    fs::write(&jobs, jobs_text).unwrap();
    let cert_path = temp.path("certificate.tsv");
    fs::write(&cert_path, cert).unwrap();
    [checkpoint, jobs, cert_path, PathBuf::from(VERIFIER)]
}

fn invoke(paths: &[PathBuf; 4], output: &Path, pins: Option<[String; 4]>) -> Output {
    let hashes = pins.unwrap_or_else(|| paths.each_ref().map(|p| sha(p)));
    Command::new(IMPORTER)
        .arg(&paths[0])
        .arg(output)
        .arg(&paths[1])
        .arg(JOB)
        .arg(&paths[2])
        .arg(&paths[3])
        .args(hashes)
        .output()
        .unwrap()
}

#[test]
fn known_one_step_sphere_certificate_imports_and_preserves_record_evidence() {
    let temp = Temp::new();
    let settings = "classifier-v6 involution=true topology=sphere-v1";
    let paths = fixture(
        &temp,
        settings,
        "same-arrow-orbit",
        "same-arrow-orbit",
        JOBS,
        CERTIFICATE,
    );
    let output = temp.path("imported.checkpoint");
    let result = invoke(&paths, &output, None);
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(String::from_utf8_lossy(&result.stdout).contains("verified-sphere-v1\tri\tidentity\t1"));
    assert!(String::from_utf8_lossy(&result.stdout)
        .contains("source_member_rows=1 target_member_rows=2"));
    let bytes = fs::read(output).unwrap();
    assert!(bytes.starts_with(b"KNOTOID_CHECKPOINT_V2"));
    let diagnostic = String::from_utf8_lossy(&bytes);
    assert!(diagnostic.contains("sphere_composite_witness_v1=keep-this"));
    assert!(diagnostic.contains("verified_spherical_connection_v1=job=ri:certificate_sha256="));
}

#[test]
fn wrong_topology_and_wrong_hash_are_rejected() {
    let temp = Temp::new();
    let paths = fixture(
        &temp,
        "classifier-v6 involution=true topology=plane-v1",
        "k",
        "k",
        JOBS,
        CERTIFICATE,
    );
    let output = temp.path("wrong-topology.checkpoint");
    let result = invoke(&paths, &output, None);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("topology=sphere-v1"));
    assert!(!output.exists());

    let paths = fixture(
        &temp,
        "classifier-v6 involution=true topology=sphere-v1",
        "k",
        "k",
        JOBS,
        CERTIFICATE,
    );
    let wrong_pins = [
        "0".repeat(64),
        sha(&paths[1]),
        sha(&paths[2]),
        sha(&paths[3]),
    ];
    let result = invoke(
        &paths,
        &temp.path("wrong-hash.checkpoint"),
        Some(wrong_pins),
    );
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("SHA-256 mismatch"));
}

#[test]
fn replay_partition_duplicate_job_and_overwrite_fail_closed() {
    let temp = Temp::new();
    let settings = "classifier-v6 involution=true topology=sphere-v1";
    let mut bad_cert = CERTIFICATE.replace("r1-:-1", "r1-:999");
    assert_ne!(bad_cert, CERTIFICATE);
    let paths = fixture(&temp, settings, "k", "k", JOBS, &bad_cert);
    let result = invoke(&paths, &temp.path("bad-replay.checkpoint"), None);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("rejected"));
    bad_cert.clear();

    let paths = fixture(&temp, settings, "key-a", "key-b", JOBS, CERTIFICATE);
    let result = invoke(&paths, &temp.path("bad-key.checkpoint"), None);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("inconsistent invariant"));

    let duplicate_jobs = format!("{JOBS}{JOBS}");
    let paths = fixture(&temp, settings, "k", "k", &duplicate_jobs, CERTIFICATE);
    let result = invoke(&paths, &temp.path("duplicate-job.checkpoint"), None);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("exactly once"));

    let paths = fixture(&temp, settings, "k", "k", JOBS, CERTIFICATE);
    let existing = temp.path("existing.checkpoint");
    fs::write(&existing, b"preserve me").unwrap();
    let result = invoke(&paths, &existing, None);
    assert!(!result.status.success());
    assert_eq!(fs::read(existing).unwrap(), b"preserve me");
}

#[test]
fn already_connected_job_returns_without_writing_checkpoint() {
    let temp = Temp::new();
    let settings = "classifier-v6 involution=true topology=sphere-v1";
    let jobs = "ri\t-1,1|-|0,1,2\t-1,1|-|0,1,2\n";
    let certificate = concat!(
        "connected-sphere-v1\tri\tidentity\t-1,1|-|0,1,2\t-1,1|-|0,1,2\t0\tsphere-v1\n",
        "transform\tidentity\t-1,1|-|0,1,2\n",
    );
    let paths = fixture(&temp, settings, "k", "k", jobs, certificate);
    let output = temp.path("already-connected.checkpoint");
    let result = invoke(&paths, &output, None);
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(String::from_utf8_lossy(&result.stdout)
        .contains("already_connected job=ri output_not_written=true"));
    assert!(!output.exists());
}
