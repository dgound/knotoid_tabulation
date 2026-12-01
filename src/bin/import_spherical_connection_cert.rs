//! Import one replayed spherical connection into a distinct checkpoint.
//! The pinned verifier establishes the move path; matching Arrow keys only
//! gate eligibility and are never evidence for joining components.
#[allow(dead_code)]
#[path = "../checkpoint.rs"]
mod checkpoint;
#[allow(dead_code)]
#[path = "../consolidation.rs"]
mod consolidation;

use knotoid::{sphere, GaussCode};
use std::{collections::BTreeSet, fs, path::Path, process::Command};

const SPHERE: consolidation::Topology = consolidation::Topology::Sphere;
const SPHERE_CONNECTION_MARKER: &str = "verified_spherical_connection_v1=";

fn check_hash(path: &Path, expected: &str) -> Result<(), String> {
    if expected.len() != 64 || !expected.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("expected SHA-256 must contain 64 hexadecimal digits".into());
    }
    let out = Command::new("shasum")
        .args(["-a", "256", "--"])
        .arg(path)
        .output()
        .map_err(|e| e.to_string())?;
    let actual = String::from_utf8_lossy(&out.stdout);
    if !out.status.success() || actual.split_whitespace().next() != Some(expected) {
        return Err(format!("SHA-256 mismatch: {}", path.display()));
    }
    Ok(())
}

fn ensure_new_output(output: &Path) -> Result<(), String> {
    if output.exists() || fs::symlink_metadata(output).is_ok() {
        return Err("output must be a new checkpoint path".into());
    }
    Ok(())
}

fn ensure_spherical_settings(settings: &str) -> Result<(), String> {
    let tokens: Vec<_> = settings.split_whitespace().collect();
    let topologies: Vec<_> = tokens
        .iter()
        .copied()
        .filter(|x| x.starts_with("topology="))
        .collect();
    if topologies.len() != 1 || topologies[0] != "topology=sphere-v1" {
        return Err("importer requires exactly topology=sphere-v1".into());
    }
    let involutions: Vec<_> = tokens
        .iter()
        .copied()
        .filter(|x| x.starts_with("involution="))
        .collect();
    if involutions.len() != 1 || involutions[0] != "involution=true" {
        return Err("importer requires the all-eight-involutions setting".into());
    }
    Ok(())
}

fn ints(field: &str, what: &str) -> Result<Vec<i32>, String> {
    field
        .split(|c: char| c == ',' || c.is_whitespace())
        .filter(|x| !x.is_empty())
        .map(|x| {
            x.parse()
                .map_err(|_| format!("invalid {what} integer {x:?}"))
        })
        .collect()
}

fn signs(field: &str) -> Result<Vec<i32>, String> {
    field
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err(format!("invalid crossing sign {c:?}")),
        })
        .collect()
}

fn encode_sphere_token(gc: &GaussCode) -> String {
    format!(
        "{}|{}|{}",
        gc.crossings
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(","),
        gc.signs
            .iter()
            .map(|s| if *s > 0 { '+' } else { '-' })
            .collect::<String>(),
        gc.endpoints
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(",")
    )
}

/// Manifest codes may carry any syntactically readable auxiliary face; it is
/// discarded before spherical canonicalization.
fn manifest_code(token: &str) -> Result<GaussCode, String> {
    let fields: Vec<_> = token.split('|').collect();
    if fields.len() != 3 {
        return Err("expected spherical GC token visits|signs|auxiliary_arcs".into());
    }
    let crossings = ints(fields[0], "crossing visit")?;
    let crossing_signs = signs(fields[1])?;
    let _auxiliary = ints(fields[2], "auxiliary arc")?;
    let code = GaussCode {
        crossings,
        signs: crossing_signs,
        endpoints: Vec::new(),
    };
    sphere::validate(&code)?;
    Ok(sphere::canonical(&code))
}

/// Certificate terminals are checked as serialized; malformed or noncanonical
/// endpoint choices are not silently repaired before replay is recorded.
fn strict_terminal(token: &str) -> Result<GaussCode, String> {
    let gc = manifest_code(token)?;
    if encode_sphere_token(&gc) != token {
        return Err("certificate terminal code is not a canonical spherical token".into());
    }
    Ok(gc)
}

fn stored_code(value: &str) -> Result<GaussCode, String> {
    if value == "empty_diagram" {
        return Ok(sphere::canonical(&GaussCode {
            crossings: Vec::new(),
            signs: Vec::new(),
            endpoints: vec![0],
        }));
    }
    manifest_code(&value.replace('\t', "|"))
}

fn unique_job<'a>(jobs: &'a str, job_id: &str) -> Result<&'a str, String> {
    let mut matches = jobs
        .lines()
        .filter(|line| line.split('\t').next() == Some(job_id));
    let row = matches.next().ok_or("job ID missing from manifest")?;
    if matches.next().is_some() {
        return Err("job ID must occur exactly once".into());
    }
    if row.split('\t').count() != 3 {
        return Err("job manifest row must have three fields".into());
    }
    Ok(row)
}

fn safe_job_id(job_id: &str) -> bool {
    !job_id.is_empty()
        && job_id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-')
}

struct CertificateHeader {
    job_id: String,
    transform: String,
    left: GaussCode,
    right: GaussCode,
    step_count: usize,
}

fn certificate_header(certificate: &str, expected_job: &str) -> Result<CertificateHeader, String> {
    let mut lines = certificate.lines();
    let header = lines.next().ok_or("empty certificate")?;
    let fields: Vec<_> = header.split('\t').collect();
    if fields.len() != 7
        || fields[0] != "connected-sphere-v1"
        || fields[1] != expected_job
        || fields[6] != "sphere-v1"
    {
        return Err("spherical certificate header/job/topology mismatch".into());
    }
    let step_count = fields[5]
        .parse::<usize>()
        .map_err(|_| "invalid certificate step count")?;
    if step_count.to_string() != fields[5] {
        return Err("certificate step count is not canonical".into());
    }
    let actual_steps = lines
        .clone()
        .filter(|line| line.split('\t').next() == Some("step"))
        .count();
    if actual_steps != step_count {
        return Err("certificate header step count does not match step rows".into());
    }
    Ok(CertificateHeader {
        job_id: fields[1].to_owned(),
        transform: fields[2].to_owned(),
        left: strict_terminal(fields[3])?,
        right: strict_terminal(fields[4])?,
        step_count,
    })
}

fn check_verifier_receipt(output: &str, header: &CertificateHeader) -> Result<(), String> {
    let expected = format!(
        "verified-sphere-v1\t{}\t{}\t{}",
        header.job_id, header.transform, header.step_count
    );
    if output.trim_end_matches(|c| c == '\r' || c == '\n') != expected {
        return Err("verifier success receipt does not match the certificate header".into());
    }
    Ok(())
}

fn verify_terminal_transform(header: &CertificateHeader) -> Result<(), String> {
    let image = consolidation::symmetry_images_in(&header.right, true, SPHERE)
        .into_iter()
        .find(|(name, _)| *name == header.transform)
        .map(|(_, image)| image)
        .ok_or("certificate names an unsupported spherical transform")?;
    if sphere::compare(&image, &header.left) != 0 {
        return Err("certificate terminal transform does not match its left terminal".into());
    }
    Ok(())
}

fn row_evidence(state: &checkpoint::Snapshot) -> Result<Vec<consolidation::RowEvidence>, String> {
    state
        .records
        .iter()
        .enumerate()
        .map(|(i, record)| {
            let mut targets = consolidation::target_history_from_diagnostic(&record.diagnostic)?
                .into_iter()
                .map(|target| sphere::canonical(&target))
                .collect::<Vec<_>>();
            if !record.target.is_empty() {
                targets.push(stored_code(&record.target)?);
            }
            Ok(consolidation::RowEvidence {
                row: i + 1,
                source: stored_code(&record.gc)?,
                targets,
                affine: record.affine.clone(),
                orbit_key: record.partition.clone(),
                authoritative_orbit: false,
                minimum_crossings: 0,
            })
        })
        .collect()
}

fn class_for_code<'a>(
    code: &GaussCode,
    classes: &'a [consolidation::Class],
    rows: &[consolidation::RowEvidence],
) -> Result<&'a consolidation::Class, String> {
    let key = consolidation::orbit_key_in(code, true, SPHERE);
    let matches: Vec<_> = classes
        .iter()
        .filter(|class| {
            class.members.iter().any(|&member| {
                consolidation::orbit_key_in(&rows[member].source, true, SPHERE) == key
                    || rows[member]
                        .targets
                        .iter()
                        .any(|target| consolidation::orbit_key_in(target, true, SPHERE) == key)
            })
        })
        .collect();
    if matches.len() != 1 {
        return Err(format!(
            "job endpoint must map to exactly one current spherical component (found {})",
            matches.len()
        ));
    }
    Ok(matches[0])
}

fn component_sets(classes: &[consolidation::Class]) -> Vec<BTreeSet<usize>> {
    let mut result = classes
        .iter()
        .map(|class| class.members.iter().copied().collect::<BTreeSet<_>>())
        .collect::<Vec<_>>();
    result.sort_by_key(|set| set.iter().next().copied().unwrap_or(usize::MAX));
    result
}

fn import_verified(
    state: &mut checkpoint::Snapshot,
    jobs: &str,
    job_id: &str,
    certificate: &str,
    certificate_sha: &str,
    verifier_stdout: &str,
) -> Result<Option<(Vec<usize>, Vec<usize>)>, String> {
    if !safe_job_id(job_id) {
        return Err("job ID must contain only ASCII letters, digits, '_' or '-'".into());
    }
    let job = unique_job(jobs, job_id)?;
    let fields: Vec<_> = job.split('\t').collect();
    let source = manifest_code(fields[1])?;
    let target = manifest_code(fields[2])?;
    let header = certificate_header(certificate, job_id)?;
    check_verifier_receipt(verifier_stdout, &header)?;
    verify_terminal_transform(&header)?;

    let before = state.clone();
    let evidence_before = row_evidence(state)?;
    let classes_before = consolidation::build_classes_in(&evidence_before, true, SPHERE)?;
    let source_class = class_for_code(&source, &classes_before, &evidence_before)?;
    let target_class = class_for_code(&target, &classes_before, &evidence_before)?;
    if source_class.leader == target_class.leader {
        return Ok(None);
    }
    if source_class.orbit_key != target_class.orbit_key {
        return Err(
            "job endpoint components have inconsistent invariant partition/orbit keys".into(),
        );
    }
    let source_leader = source_class.leader;
    let target_leader = target_class.leader;
    let source_members = source_class.members.clone();
    let target_members = target_class.members.clone();
    let expected_merged = source_members
        .iter()
        .chain(&target_members)
        .copied()
        .collect::<BTreeSet<_>>();
    if expected_merged.len() != source_members.len() + target_members.len() {
        return Err("pre-import components overlap unexpectedly".into());
    }
    let mut expected_sets = component_sets(&classes_before);
    expected_sets.retain(|set| set != &source_members.iter().copied().collect());
    expected_sets.retain(|set| set != &target_members.iter().copied().collect());
    expected_sets.push(expected_merged);
    expected_sets.sort_by_key(|set| set.iter().next().copied().unwrap_or(usize::MAX));

    for (leader, terminal) in [
        (source_leader, &header.left),
        (target_leader, &header.right),
    ] {
        let record = &mut state.records[leader];
        let mut history = consolidation::target_history_from_diagnostic(&record.diagnostic)?;
        history.push(terminal.clone());
        let prior = consolidation::diagnostic_without_history(&record.diagnostic);
        let annotation =
            format!("{SPHERE_CONNECTION_MARKER}job={job_id}:certificate_sha256={certificate_sha}");
        let base = if prior.is_empty() {
            annotation
        } else {
            format!("{prior}; {annotation}")
        };
        record.diagnostic = consolidation::attach_target_history(&base, &history);
    }

    for (index, (old, new)) in before.records.iter().zip(&state.records).enumerate() {
        if index == source_leader || index == target_leader {
            if old.gc != new.gc
                || old.partition != new.partition
                || old.status != new.status
                || old.target != new.target
                || old.affine != new.affine
                || !consolidation::diagnostic_without_history(&new.diagnostic)
                    .starts_with(consolidation::diagnostic_without_history(&old.diagnostic))
            {
                return Err("unexpected leader record change or lost diagnostic evidence".into());
            }
            let old_history = consolidation::target_history_from_diagnostic(&old.diagnostic)?
                .into_iter()
                .map(|gc| gc.format())
                .collect::<BTreeSet<_>>();
            let new_history = consolidation::target_history_from_diagnostic(&new.diagnostic)?
                .into_iter()
                .map(|gc| gc.format())
                .collect::<BTreeSet<_>>();
            if !old_history.is_subset(&new_history) {
                return Err("leader target history was not preserved".into());
            }
        } else if old != new {
            return Err("unexpected nonleader record change".into());
        }
    }
    if before.input != state.input
        || before.settings != state.settings
        || before.round != state.round
        || before.stable != state.stable
        || before.records.len() != state.records.len()
    {
        return Err("unexpected checkpoint header or row-count change".into());
    }
    let evidence_after = row_evidence(state)?;
    let classes_after = consolidation::build_classes_in(&evidence_after, true, SPHERE)?;
    if component_sets(&classes_after) != expected_sets {
        return Err("certificate import would merge an unintended component".into());
    }
    Ok(Some((
        source_members.iter().map(|r| r + 1).collect(),
        target_members.iter().map(|r| r + 1).collect(),
    )))
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.len() != 10 {
        return Err("usage: import_spherical_connection_cert CHECKPOINT NEW_CHECKPOINT JOBS JOB_ID CERTIFICATE VERIFIER CHECKPOINT_SHA JOBS_SHA CERTIFICATE_SHA VERIFIER_SHA".into());
    }
    let input = Path::new(&args[0]);
    let output = Path::new(&args[1]);
    ensure_new_output(output)?;
    let jobs_path = Path::new(&args[2]);
    let certificate_path = Path::new(&args[4]);
    let verifier_path = Path::new(&args[5]);
    let pins = [
        (input, args[6].as_str()),
        (jobs_path, args[7].as_str()),
        (certificate_path, args[8].as_str()),
        (verifier_path, args[9].as_str()),
    ];
    for (path, hash) in pins {
        check_hash(path, hash)?;
    }
    let mut state = checkpoint::load(input).map_err(|e| e.to_string())?;
    ensure_spherical_settings(&state.settings)?;
    let jobs = fs::read_to_string(jobs_path).map_err(|e| e.to_string())?;
    unique_job(&jobs, &args[3])?;
    let certificate = fs::read_to_string(certificate_path).map_err(|e| e.to_string())?;
    let header = certificate_header(&certificate, &args[3])?;
    let verification = Command::new(verifier_path)
        .args(["--verify", "--sphere"])
        .arg(jobs_path)
        .arg(&args[3])
        .arg(certificate_path)
        .output()
        .map_err(|e| format!("cannot invoke pinned spherical verifier: {e}"))?;
    if !verification.status.success() {
        return Err(format!(
            "spherical certificate rejected: {}",
            String::from_utf8_lossy(&verification.stderr)
        ));
    }
    let verifier_stdout = String::from_utf8_lossy(&verification.stdout);
    let imported = import_verified(
        &mut state,
        &jobs,
        &args[3],
        &certificate,
        &args[8],
        &verifier_stdout,
    )?;
    for (path, hash) in pins {
        check_hash(path, hash)?;
    }
    let Some((source_members, target_members)) = imported else {
        println!("already_connected job={} output_not_written=true", args[3]);
        return Ok(());
    };
    ensure_new_output(output)?;
    checkpoint::save(output, &state).map_err(|e| e.to_string())?;
    if checkpoint::load(output).map_err(|e| e.to_string())? != state {
        return Err("spherical checkpoint readback mismatch".into());
    }
    print!("{verifier_stdout}");
    println!(
        "imported_sphere_round={} records={} source_member_rows={} target_member_rows={}",
        state.round,
        state.records.len(),
        source_members
            .iter()
            .map(usize::to_string)
            .collect::<Vec<_>>()
            .join(","),
        target_members
            .iter()
            .map(usize::to_string)
            .collect::<Vec<_>>()
            .join(",")
    );
    let _ = header;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("import_spherical_connection_cert: {error}");
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn topology_and_all_eight_settings_are_required() {
        assert!(ensure_spherical_settings("involution=true topology=sphere-v1").is_ok());
        assert!(ensure_spherical_settings("involution=true topology=plane-v1").is_err());
        assert!(ensure_spherical_settings("involution=false topology=sphere-v1").is_err());
        assert!(
            ensure_spherical_settings("involution=true topology=sphere-v1 topology=plane-v1")
                .is_err()
        );
    }

    #[test]
    fn sphere_auxiliary_choices_normalize_for_manifest_matching() {
        let a = manifest_code("-1,2,1,-2|--|0").unwrap();
        let b = manifest_code("-1,2,1,-2|--|0,1,2,3,4").unwrap();
        assert_eq!(sphere::compare(&a, &b), 0);
        assert_eq!(
            consolidation::orbit_key_in(&a, true, SPHERE),
            consolidation::orbit_key_in(&b, true, SPHERE)
        );
    }

    #[test]
    fn endpoints_found_in_saved_target_history_not_only_source_rows() {
        let curl = manifest_code("-1,1|-|0,1,2").unwrap();
        let rows = vec![consolidation::RowEvidence {
            row: 1,
            source: sphere::canonical(&GaussCode {
                crossings: vec![],
                signs: vec![],
                endpoints: vec![0],
            }),
            targets: vec![curl.clone()],
            affine: String::new(),
            orbit_key: "same-key".into(),
            authoritative_orbit: false,
            minimum_crossings: 0,
        }];
        assert_ne!(
            consolidation::orbit_key_in(&rows[0].source, true, SPHERE),
            consolidation::orbit_key_in(&curl, true, SPHERE)
        );
        let classes = consolidation::build_classes_in(&rows, true, SPHERE).unwrap();
        let class = class_for_code(&curl, &classes, &rows).unwrap();
        assert_eq!(class.members, [0]);
    }

    #[test]
    fn certificate_terminals_must_be_canonical_tokens() {
        let gc = sphere::canonical(&GaussCode {
            crossings: vec![-1, 2, 1, -2],
            signs: vec![-1, -1],
            endpoints: vec![0],
        });
        let token = encode_sphere_token(&gc);
        assert!(strict_terminal(&token).is_ok());
        let noncanonical = format!(
            "{} {}|{}|{}",
            gc.crossings[0],
            gc.crossings[1..]
                .iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(" "),
            token.split('|').nth(1).unwrap(),
            token.split('|').nth(2).unwrap()
        );
        assert!(strict_terminal(&noncanonical).is_err());
    }

    #[test]
    fn duplicate_jobs_and_existing_outputs_fail_closed() {
        assert!(unique_job("j\t|\t|0\nj\t|\t|0\n", "j")
            .unwrap_err()
            .contains("exactly once"));
        assert!(ensure_new_output(Path::new("/dev/null")).is_err());
    }

    #[test]
    fn verifier_receipt_is_bound_to_job_transform_and_steps() {
        let header = CertificateHeader {
            job_id: "j".into(),
            transform: "identity".into(),
            left: sphere::canonical(&GaussCode {
                crossings: vec![],
                signs: vec![],
                endpoints: vec![0],
            }),
            right: sphere::canonical(&GaussCode {
                crossings: vec![],
                signs: vec![],
                endpoints: vec![0],
            }),
            step_count: 0,
        };
        assert!(check_verifier_receipt("verified-sphere-v1\tj\tidentity\t0\n", &header).is_ok());
        assert!(
            check_verifier_receipt("verified-sphere-v1\tother\tidentity\t0\n", &header).is_err()
        );
    }
}
