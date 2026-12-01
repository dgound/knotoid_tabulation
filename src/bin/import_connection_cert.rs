//! Import one externally replayed connection into a NEW checkpoint.
//! The classifier's own serializer and component/history code are reused.
#[allow(dead_code)]
#[path = "../checkpoint.rs"]
mod checkpoint;
#[allow(dead_code)]
#[path = "../consolidation.rs"]
mod consolidation;

use knotoid::GaussCode;
use std::{fs, path::Path, process::Command};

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
    let find = |g: &GaussCode| -> Result<&consolidation::Class, String> {
        let matches: Vec<_> = classes.iter().filter(|c| &c.representative == g).collect();
        if matches.len() != 1 {
            return Err("job endpoint is not one unique current representative".into());
        }
        Ok(matches[0])
    };
    let source_class = find(&source)?;
    let target_class = find(&target)?;
    if source_class.leader == target_class.leader {
        return Err("components are already connected".into());
    }
    for (side, class, terminal) in [
        ("source", source_class, left_terminal),
        ("target", target_class, right_terminal),
    ] {
        let record = &mut state.records[class.leader];
        let mut history = consolidation::target_history_from_diagnostic(&record.diagnostic)?;
        history.push(terminal);
        let annotation = format!(
            "{}; verified_connection_job={}; certificate_sha256={}",
            consolidation::diagnostic_without_history(&record.diagnostic),
            a[3],
            a[8]
        );
        record.diagnostic = consolidation::attach_target_history(&annotation, &history);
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
        if i == source_class.leader || i == target_class.leader {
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
    use super::ensure_supported_topology;

    #[test]
    fn spherical_checkpoint_settings_are_rejected() {
        let error = ensure_supported_topology("involution=true\ntopology=sphere-v1").unwrap_err();
        assert!(error.contains("spherical checkpoints are unsupported"));
    }

    #[test]
    fn settings_without_spherical_topology_remain_supported() {
        ensure_supported_topology("involution=true\nmax_crossings=6").unwrap();
    }
}
