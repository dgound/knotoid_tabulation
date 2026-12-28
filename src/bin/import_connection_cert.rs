//! Import one externally replayed connection into a NEW checkpoint.
//! The classifier's own serializer and component/history code are reused.
#[allow(dead_code)]
#[path = "../checkpoint.rs"]
mod checkpoint;
#[allow(dead_code)]
#[path = "../consolidation.rs"]
mod consolidation;

use knotoid::GaussCode;
use std::{collections::BTreeSet, fs, path::Path, process::Command};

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

fn ensure_supported_topology(settings: &str) -> Result<(), String> {
    if settings
        .split_whitespace()
        .any(|setting| setting == "topology=sphere-v1")
    {
        return Err(
            "spherical checkpoints are unsupported by the planar connection importer".into(),
        );
    }
    Ok(())
}

fn ensure_planar_involutions(settings: &str) -> Result<(), String> {
    let first_line = settings.lines().next().unwrap_or("");
    let tokens: Vec<_> = first_line.split_whitespace().collect();
    let declarations: Vec<_> = tokens
        .iter()
        .copied()
        .filter(|x| x.starts_with("involution="))
        .collect();
    if declarations.len() != 1 || declarations[0] != "involution=true" {
        return Err("connection importer requires the all-eight-involutions setting".into());
    }
    Ok(())
}

// These strings have already passed the pinned verifier's strict validation.
fn pipe_code(s: &str) -> Result<GaussCode, String> {
    let parts: Vec<_> = s.split('|').collect();
    if parts.len() != 3 {
        return Err("expected visits|signs|exterior".into());
    }
    let ints = |x: &str| -> Result<Vec<i32>, String> {
        x.split(|c: char| c == ',' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(|x| x.parse().map_err(|_| "invalid integer".into()))
            .collect()
    };
    let signs = parts[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err("invalid sign".to_string()),
        })
        .collect::<Result<_, _>>()?;
    Ok(GaussCode {
        crossings: ints(parts[0])?,
        signs,
        endpoints: ints(parts[2])?,
    })
}

fn stored_code(s: &str) -> Result<GaussCode, String> {
    if s == "empty_diagram" {
        return Ok(GaussCode {
            crossings: vec![],
            signs: vec![],
            endpoints: vec![0],
        });
    }
    pipe_code(&s.replace('\t', "|"))
}

/// Resolve an endpoint only through an exact permitted planar orbit already
/// owned by a component's source or saved target/history. Partition equality
/// is deliberately not consulted here: it is a gate after ownership lookup.
fn class_for_code<'a>(
    code: &GaussCode,
    classes: &'a [consolidation::Class],
    rows: &[consolidation::RowEvidence],
) -> Result<&'a consolidation::Class, String> {
    let key = consolidation::orbit_key(code, true);
    let matches: Vec<_> = classes
        .iter()
        .filter(|class| {
            class.members.iter().any(|&member| {
                consolidation::orbit_key(&rows[member].source, true) == key
                    || rows[member]
                        .targets
                        .iter()
                        .any(|target| consolidation::orbit_key(target, true) == key)
            })
        })
        .collect();
    if matches.len() != 1 {
        return Err(format!(
            "job endpoint must map to exactly one current component (found {})",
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

fn expected_union_sets(
    classes: &[consolidation::Class],
    source_members: &[usize],
    target_members: &[usize],
) -> Result<Vec<BTreeSet<usize>>, String> {
    let source: BTreeSet<_> = source_members.iter().copied().collect();
    let target: BTreeSet<_> = target_members.iter().copied().collect();
    if source.is_empty() || target.is_empty() || !source.is_disjoint(&target) {
        return Err("pre-import components are empty or overlap".into());
    }
    let mut expected = component_sets(classes);
    if expected.iter().filter(|set| **set == source).count() != 1
        || expected.iter().filter(|set| **set == target).count() != 1
    {
        return Err("endpoint membership does not identify two unique components".into());
    }
    expected.retain(|set| set != &source && set != &target);
    expected.push(source.union(&target).copied().collect());
    expected.sort_by_key(|set| set.iter().next().copied().unwrap_or(usize::MAX));
    Ok(expected)
}

fn append_connection_history(
    record: &mut checkpoint::Record,
    terminal: GaussCode,
    job_id: &str,
    certificate_sha: &str,
) -> Result<(), String> {
    let mut history = consolidation::target_history_from_diagnostic(&record.diagnostic)?;
    history.push(terminal);
    let base = consolidation::diagnostic_without_history(&record.diagnostic);
    let annotation =
        format!("{base}; verified_connection_job={job_id}; certificate_sha256={certificate_sha}");
    record.diagnostic = consolidation::attach_target_history(&annotation, &history);
    Ok(())
}

fn run() -> Result<(), String> {
    let a: Vec<String> = std::env::args().skip(1).collect();
    if a.len() != 10 {
        return Err("usage: import_connection_cert CHECKPOINT NEW_CHECKPOINT JOBS JOB_ID CERTIFICATE VERIFIER CHECKPOINT_SHA JOBS_SHA CERTIFICATE_SHA VERIFIER_SHA".into());
    }
    let input = Path::new(&a[0]);
    let output = Path::new(&a[1]);
    if output.exists() {
        return Err("output must be a new checkpoint path".into());
    }
    let pins = [
        (input, a[6].as_str()),
        (Path::new(&a[2]), a[7].as_str()),
        (Path::new(&a[4]), a[8].as_str()),
        (Path::new(&a[5]), a[9].as_str()),
    ];
    for (p, hash) in pins {
        check_hash(p, hash)?;
    }
    // This importer rebuilds components with planar exterior-region rules.
    // Reject spherical checkpoints before certificate replay or any component lookup.
    let mut state = checkpoint::load(input).map_err(|e| e.to_string())?;
    ensure_supported_topology(&state.settings)?;
    let verification = Command::new(&a[5])
        .args(["--verify", &a[2], &a[3], &a[4]])
        .output()
        .map_err(|e| e.to_string())?;
    if !verification.status.success() {
        return Err(format!(
            "certificate rejected: {}",
            String::from_utf8_lossy(&verification.stderr)
        ));
    }
    let jobs = fs::read_to_string(&a[2]).map_err(|e| e.to_string())?;
    let matching: Vec<_> = jobs
        .lines()
        .filter(|l| l.split('\t').next() == Some(a[3].as_str()))
        .collect();
    if matching.len() != 1 {
        return Err("job ID must occur exactly once".into());
    }
    let job: Vec<_> = matching[0].split('\t').collect();
    if job.len() != 3 {
        return Err("invalid job row".into());
    }
    let source = pipe_code(job[1])?;
    let target = pipe_code(job[2])?;
    let cert = fs::read_to_string(&a[4]).map_err(|e| e.to_string())?;
    let header: Vec<_> = cert
        .lines()
        .next()
        .ok_or("empty certificate")?
        .split('\t')
        .collect();
    if header.len() != 6 || header[0] != "connected" || header[1] != a[3] {
        return Err("certificate/job mismatch".into());
    }
    let left_terminal = pipe_code(header[3])?;
    let right_terminal = pipe_code(header[4])?;
    if !consolidation::symmetry_images(&right_terminal, true)
        .iter()
        .any(|(name, image)| *name == header[2] && image == &left_terminal)
    {
        return Err("terminal involution mismatch".into());
    }
    if !state
        .settings
        .lines()
        .next()
        .unwrap_or("")
        .split_whitespace()
        .any(|x| x == "involution=true")
    {
        return Err("connection importer requires the all-eight-involutions convention".into());
    }
    ensure_planar_involutions(&state.settings)?;
    let before = state.clone();
    let evidence = state
        .records
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let mut targets = consolidation::target_history_from_diagnostic(&r.diagnostic)?;
            if !r.target.is_empty() {
                targets.push(stored_code(&r.target)?);
            }
            Ok(consolidation::RowEvidence {
                row: i + 1,
                source: stored_code(&r.gc)?,
                targets,
                affine: r.affine.clone(),
                orbit_key: r.partition.clone(),
                authoritative_orbit: false,
                minimum_crossings: 0,
            })
        })
        .collect::<Result<Vec<_>, String>>()?;
    let classes = consolidation::build_classes(&evidence, true)?;
    let source_class = class_for_code(&source, &classes, &evidence)?;
    let target_class = class_for_code(&target, &classes, &evidence)?;
    if source_class.leader == target_class.leader {
        return Err("components are already connected".into());
    }
    if source_class.orbit_key != target_class.orbit_key {
        return Err("job endpoint components have inconsistent invariant partitions".into());
    }
    let source_leader = source_class.leader;
    let target_leader = target_class.leader;
    let source_members = source_class.members.clone();
    let target_members = target_class.members.clone();
    let expected_sets = expected_union_sets(&classes, &source_members, &target_members)?;
    for (side, class, terminal) in [
        ("source", source_class, left_terminal),
        ("target", target_class, right_terminal),
    ] {
        let record = &mut state.records[class.leader];
        append_connection_history(record, terminal, &a[3], &a[8])?;
        println!(
            "{side}_member_rows={}",
            class
                .members
                .iter()
                .map(|r| (r + 1).to_string())
                .collect::<Vec<_>>()
                .join(",")
        );
    }
    for (i, (old, new)) in before.records.iter().zip(&state.records).enumerate() {
        let mut expected = old.clone();
        if i == source_leader || i == target_leader {
            expected.diagnostic = new.diagnostic.clone();
        }
        if &expected != new {
            return Err("unexpected record change".into());
        }
    }
    if before.input != state.input
        || before.settings != state.settings
        || before.round != state.round
        || before.stable != state.stable
    {
        return Err("unexpected checkpoint header change".into());
    }
    let evidence_after = state
        .records
        .iter()
        .enumerate()
        .map(|(i, r)| {
            let mut targets = consolidation::target_history_from_diagnostic(&r.diagnostic)?;
            if !r.target.is_empty() {
                targets.push(stored_code(&r.target)?);
            }
            Ok(consolidation::RowEvidence {
                row: i + 1,
                source: stored_code(&r.gc)?,
                targets,
                affine: r.affine.clone(),
                orbit_key: r.partition.clone(),
                authoritative_orbit: false,
                minimum_crossings: 0,
            })
        })
        .collect::<Result<Vec<_>, String>>()?;
    let classes_after = consolidation::build_classes(&evidence_after, true)?;
    if component_sets(&classes_after) != expected_sets {
        return Err("certificate import would merge an unintended component".into());
    }
    for (p, hash) in pins {
        check_hash(p, hash)?;
    }
    if output.exists() {
        return Err("output appeared during verification".into());
    }
    checkpoint::save(output, &state).map_err(|e| e.to_string())?;
    if checkpoint::load(output).map_err(|e| e.to_string())? != state {
        return Err("checkpoint readback mismatch".into());
    }
    print!("{}", String::from_utf8_lossy(&verification.stdout));
    println!(
        "imported_round={} records={}",
        state.round,
        state.records.len()
    );
    Ok(())
}

fn main() {
    if let Err(e) = run() {
        eprintln!("import_connection_cert: {e}");
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::{
        append_connection_history, class_for_code, component_sets, ensure_planar_involutions,
        ensure_supported_topology, expected_union_sets,
    };
    use crate::consolidation::{self, RowEvidence};
    use knotoid::GaussCode;
    use std::collections::BTreeSet;

    fn gc(visits: &[i32], signs: &[i32], endpoints: &[i32]) -> GaussCode {
        GaussCode {
            crossings: visits.to_vec(),
            signs: signs.to_vec(),
            endpoints: endpoints.to_vec(),
        }
    }

    fn row(row: usize, source: GaussCode, targets: Vec<GaussCode>) -> RowEvidence {
        RowEvidence {
            row,
            source,
            targets,
            affine: String::new(),
            orbit_key: "same-partition".into(),
            authoritative_orbit: false,
            minimum_crossings: 0,
        }
    }

    #[test]
    fn spherical_checkpoint_settings_are_rejected() {
        let error = ensure_supported_topology("involution=true\ntopology=sphere-v1").unwrap_err();
        assert!(error.contains("spherical checkpoints are unsupported"));
    }

    #[test]
    fn settings_without_spherical_topology_remain_supported() {
        ensure_supported_topology("involution=true\nmax_crossings=6").unwrap();
    }

    #[test]
    fn all_eight_planar_involutions_are_required() {
        ensure_planar_involutions("involution=true max_crossings=6").unwrap();
        ensure_planar_involutions("involution=true\nmetadata=involution=false").unwrap();
        assert!(ensure_planar_involutions("involution=false").is_err());
        assert!(ensure_planar_involutions("involution=true involution=true").is_err());
    }

    #[test]
    fn endpoint_ownership_includes_nonleader_sources_and_saved_history() {
        let empty = gc(&[], &[], &[0]);
        let curl = gc(&[-1, 1], &[-1], &[0, 1, 2]);
        let other = gc(&[-1, 1], &[1], &[0, 1, 2]);
        let rows = vec![
            row(1, empty.clone(), vec![curl.clone()]),
            row(2, curl.clone(), vec![]),
        ];
        let classes = consolidation::build_classes(&rows, true).unwrap();
        assert_eq!(classes.len(), 1);
        assert_eq!(
            class_for_code(&curl, &classes, &rows).unwrap().members,
            [0, 1]
        );
        assert_eq!(component_sets(&classes), vec![BTreeSet::from([0, 1])]);
        let images = consolidation::symmetry_images(&curl, true);
        assert_eq!(images.len(), 8);
        for (_, image) in images {
            assert_eq!(
                class_for_code(&image, &classes, &rows).unwrap().members,
                [0, 1]
            );
        }

        let history_rows = vec![row(1, empty.clone(), vec![other.clone()])];
        let history_classes = consolidation::build_classes(&history_rows, true).unwrap();
        assert_eq!(
            class_for_code(&other, &history_classes, &history_rows)
                .unwrap()
                .members,
            [0]
        );

        // Exercise source ownership independently of a matching saved target.
        let source_rows = vec![row(1, empty.clone(), vec![]), row(2, curl.clone(), vec![])];
        let source_only_class = consolidation::Class {
            leader: 0,
            members: vec![0, 1],
            representative: empty,
            representative_row: 0,
            representative_kind: "source",
            orbit_key: "same-partition".into(),
            minimum_crossings: 0,
            affine: None,
            target_history: vec![],
        };
        assert_eq!(
            class_for_code(&curl, &[source_only_class], &source_rows)
                .unwrap()
                .leader,
            0
        );
    }

    #[test]
    fn equal_partition_does_not_create_ownership_or_connection() {
        let a = gc(&[], &[], &[0]);
        let b = gc(&[-1, 1], &[-1], &[0, 1, 2]);
        let rows = vec![row(1, a, vec![]), row(2, b, vec![])];
        let classes = consolidation::build_classes(&rows, true).unwrap();
        assert_eq!(classes.len(), 2);
        assert!(class_for_code(
            &gc(&[-1, 1, 2, -2], &[1, 1], &[0, 1, 2, 3, 4]),
            &classes,
            &rows
        )
        .is_err());
        assert_eq!(
            component_sets(&classes),
            vec![BTreeSet::from([0]), BTreeSet::from([1])]
        );
    }

    #[test]
    fn expected_import_union_keeps_unrelated_component_separate() {
        let rows = vec![
            row(1, gc(&[], &[], &[0]), vec![]),
            row(2, gc(&[-1, 1], &[-1], &[0, 1, 2]), vec![]),
            row(3, gc(&[-1, 1, 2, -2], &[1, 1], &[0, 1, 2, 3, 4]), vec![]),
        ];
        let classes = consolidation::build_classes(&rows, true).unwrap();
        assert_eq!(classes.len(), 3);
        let expected = expected_union_sets(&classes, &[0], &[1]).unwrap();
        assert_eq!(expected, vec![BTreeSet::from([0, 1]), BTreeSet::from([2])]);
        assert!(expected_union_sets(&classes, &[0, 1], &[1]).is_err());
    }

    #[test]
    fn imported_history_preserves_certified_composite_diagnostic_and_status() {
        let terminal = gc(&[-1, 1], &[-1], &[0, 1, 2]);
        let original_history = gc(&[], &[], &[0]);
        let diagnostic = consolidation::attach_target_history(
            "certified_composite_witness=proof-1",
            &[original_history.clone()],
        );
        let mut record = crate::checkpoint::Record {
            gc: "empty_diagram".into(),
            partition: "same-partition".into(),
            status: "composite".into(),
            diagnostic,
            target: String::new(),
            affine: String::new(),
        };
        append_connection_history(&mut record, terminal.clone(), "job-1", &"a".repeat(64)).unwrap();
        assert_eq!(record.status, "composite");
        assert!(
            consolidation::diagnostic_without_history(&record.diagnostic)
                .contains("certified_composite_witness=proof-1")
        );
        let history = consolidation::target_history_from_diagnostic(&record.diagnostic).unwrap();
        assert_eq!(history.len(), 2);
        assert!(history.contains(&original_history));
        assert!(history.contains(&terminal));
    }
}
