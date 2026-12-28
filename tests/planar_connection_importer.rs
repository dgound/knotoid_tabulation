#[path = "../src/checkpoint.rs"]
mod checkpoint;
#[path = "../src/consolidation.rs"]
mod consolidation;

use knotoid::GaussCode;
use std::{fs, path::PathBuf, process::Command, time::SystemTime};

struct Temp(PathBuf);
impl Temp {
    fn new() -> Self {
        let stamp = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let path =
            std::env::temp_dir().join(format!("planar-import-e2e-{}-{stamp}", std::process::id()));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}
impl Drop for Temp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn code(visits: &[i32], signs: &[i32], exterior: &[i32]) -> GaussCode {
    GaussCode {
        crossings: visits.to_vec(),
        signs: signs.to_vec(),
        endpoints: exterior.to_vec(),
    }
}

fn stored_code(value: &str) -> GaussCode {
    if value == "empty_diagram" {
        code(&[], &[], &[0])
    } else {
        GaussCode::parse(value)
    }
}

fn manifest_code(gc: &GaussCode) -> String {
    let visits = gc
        .crossings
        .iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(",");
    let signs = gc
        .signs
        .iter()
        .map(|&sign| if sign > 0 { '+' } else { '-' })
        .collect::<String>();
    let exterior = gc
        .endpoints
        .iter()
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(",");
    format!("{visits}|{signs}|{exterior}")
}

fn hash(path: &PathBuf) -> String {
    let output = Command::new("shasum")
        .args(["-a", "256", "--"])
        .arg(path)
        .output()
        .unwrap();
    assert!(output.status.success());
    String::from_utf8(output.stdout)
        .unwrap()
        .split_whitespace()
        .next()
        .unwrap()
        .to_owned()
}

#[test]
fn replays_and_imports_history_only_endpoints_as_exact_union() {
    let tmp = Temp::new();
    let source_member = code(&[], &[], &[0]);
    let target_history = code(&[-1, 1], &[-1], &[0, 1, 2]);
    let component_a_rep = code(&[-1, 2, 1, -2], &[1, 1], &[0, 1, 2, 3, 4]);
    let component_b_rep = code(&[-1, 2, 3, 1, -2, -3], &[1, 1, 1], &[0, 1, 2, 3, 4, 5, 6]);
    let unrelated = code(&[-1, 1, 2, -2], &[1, 1], &[0, 1, 2, 3, 4]);
    let history_a =
        consolidation::attach_target_history("component_a_note=keep", &[source_member.clone()]);
    let history_b = consolidation::attach_target_history(
        "certified_composite_witness=component_b",
        &[target_history.clone()],
    );
    let checkpoint_path = tmp.0.join("source.checkpoint");
    let output_path = tmp.0.join("imported.checkpoint");
    checkpoint::save(
        &checkpoint_path,
        &checkpoint::Snapshot {
            input: "frozen-input.tsv".into(),
            settings: "involution=true\nmax_crossings=6".into(),
            round: 17,
            stable: 4,
            records: vec![
                checkpoint::Record {
                    gc: component_a_rep.format(),
                    partition: "partition-X".into(),
                    status: "candidate_prime".into(),
                    diagnostic: history_a,
                    target: String::new(),
                    affine: "affine-same-partition".into(),
                },
                checkpoint::Record {
                    gc: source_member.format(),
                    partition: "partition-X".into(),
                    status: "unresolved".into(),
                    diagnostic: "nonleader_source=preserve".into(),
                    target: String::new(),
                    affine: "affine-same-partition".into(),
                },
                checkpoint::Record {
                    gc: component_b_rep.format(),
                    partition: "partition-X".into(),
                    status: "composite".into(),
                    diagnostic: history_b,
                    target: String::new(),
                    affine: "affine-same-partition".into(),
                },
                checkpoint::Record {
                    gc: unrelated.format(),
                    partition: "partition-X".into(),
                    status: "candidate_prime".into(),
                    diagnostic: "unrelated_component=preserve".into(),
                    target: String::new(),
                    affine: "affine-same-partition".into(),
                },
            ],
        },
    )
    .unwrap();
    let before = checkpoint::load(&checkpoint_path).unwrap();
    let before_evidence = before
        .records
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let mut targets = consolidation::target_history_from_diagnostic(&r.diagnostic).unwrap();
            if !r.target.is_empty() {
                targets.push(stored_code(&r.target));
            }
            consolidation::RowEvidence {
                row: i + 1,
                source: stored_code(&r.gc),
                targets,
                affine: r.affine.clone(),
                orbit_key: r.partition.clone(),
                authoritative_orbit: false,
                minimum_crossings: 0,
            }
        })
        .collect::<Vec<_>>();
    assert_eq!(
        consolidation::build_classes(&before_evidence, true)
            .unwrap()
            .len(),
        3
    );

    let jobs_path = tmp.0.join("jobs.tsv");
    fs::write(
        &jobs_path,
        format!(
            "job_id\tsource_gc\ttarget_gc\njob-r1\t{}\t{}\n",
            manifest_code(&source_member),
            manifest_code(&target_history)
        ),
    )
    .unwrap();
    let cert_path = tmp.0.join("connection.tsv");
    let search = Command::new(env!("CARGO_BIN_EXE_gauss_connect"))
        .arg(&jobs_path)
        .args(["job-r1", "1", "2000"])
        .arg(tmp.0.join("frontier.gcs5"))
        .arg(&cert_path)
        .output()
        .unwrap();
    assert!(
        search.status.success(),
        "{}",
        String::from_utf8_lossy(&search.stderr)
    );

    let verifier = PathBuf::from(env!("CARGO_BIN_EXE_gauss_connect"));
    let import = Command::new(env!("CARGO_BIN_EXE_import_connection_cert"))
        .arg(&checkpoint_path)
        .arg(&output_path)
        .arg(&jobs_path)
        .arg("job-r1")
        .arg(&cert_path)
        .arg(&verifier)
        .arg(hash(&checkpoint_path))
        .arg(hash(&jobs_path))
        .arg(hash(&cert_path))
        .arg(hash(&verifier))
        .output()
        .unwrap();
    assert!(
        import.status.success(),
        "{}",
        String::from_utf8_lossy(&import.stderr)
    );
    let cert_text = fs::read_to_string(&cert_path).unwrap();
    let cert_header = cert_text
        .lines()
        .next()
        .unwrap()
        .split('\t')
        .collect::<Vec<_>>();
    let left_terminal = GaussCode::parse(&cert_header[3].replace('|', "\t"));
    let right_terminal = GaussCode::parse(&cert_header[4].replace('|', "\t"));

    let imported = checkpoint::load(&output_path).unwrap();
    let original = checkpoint::load(&checkpoint_path).unwrap();
    assert_eq!(imported.input, original.input);
    assert_eq!(imported.settings, original.settings);
    assert_eq!(imported.round, original.round);
    assert_eq!(imported.stable, original.stable);
    assert_eq!(imported.records.len(), 4);
    assert_eq!(imported.records[1], original.records[1]);
    assert_eq!(imported.records[3], original.records[3]);
    assert_eq!(imported.records[0].status, "candidate_prime");
    assert_eq!(imported.records[2].status, "composite");
    assert_eq!(imported.records[0].affine, "affine-same-partition");
    assert_eq!(imported.records[2].affine, "affine-same-partition");
    assert!(
        consolidation::diagnostic_without_history(&imported.records[2].diagnostic)
            .contains("certified_composite_witness=component_b")
    );
    assert!(
        consolidation::target_history_from_diagnostic(&imported.records[0].diagnostic)
            .unwrap()
            .contains(&left_terminal)
    );
    assert!(
        consolidation::target_history_from_diagnostic(&imported.records[2].diagnostic)
            .unwrap()
            .iter()
            .any(|gc| gc == &target_history)
    );
    assert!(
        consolidation::target_history_from_diagnostic(&imported.records[2].diagnostic)
            .unwrap()
            .contains(&right_terminal)
    );

    let evidence = imported
        .records
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let mut targets = consolidation::target_history_from_diagnostic(&r.diagnostic).unwrap();
            if !r.target.is_empty() {
                targets.push(stored_code(&r.target));
            }
            consolidation::RowEvidence {
                row: i + 1,
                source: stored_code(&r.gc),
                targets,
                affine: r.affine.clone(),
                orbit_key: r.partition.clone(),
                authoritative_orbit: false,
                minimum_crossings: 0,
            }
        })
        .collect::<Vec<_>>();
    let classes = consolidation::build_classes(&evidence, true).unwrap();
    assert_eq!(classes.len(), 2);
    let merged = classes
        .iter()
        .find(|class| class.members.len() == 3)
        .unwrap();
    assert_eq!(merged.members, [0, 1, 2]);
    assert_eq!(merged.representative, source_member);
    assert!(classes.iter().any(|class| class.members == [3]));
}
