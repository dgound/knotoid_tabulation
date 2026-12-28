//! Bounded reduction search and affine refinement. No primeness claims.
use crate::checkpoint::{self, Record, Snapshot};
use crate::consolidation::{self, Class, RowEvidence};
use knotoid::rules;
use knotoid::sphere;
use knotoid::{affine, *};
use rayon::prelude::*;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

struct Options {
    input: PathBuf,
    checkpoint: PathBuf,
    output: PathBuf,
    deterministic: bool,
    first: usize,
    second: usize,
    seed: u64,
    involution: bool,
    resume: bool,
    max_rounds: usize,
    stall_rounds: usize,
    max_seconds: Option<Duration>,
    affine_max_size: usize,
    minimality: Option<PathBuf>,
    rules_budget: usize,
    rules_only: bool,
    separations: Option<PathBuf>,
    complete_through: Option<usize>,
    migrate_v2: bool,
    known_primes: Option<PathBuf>,
    attach_known_primes: bool,
    factor_invariants: Option<PathBuf>,
    sphere_factor_invariants: Option<PathBuf>,
    attach_sphere_factors: bool,
    sphere: bool,
}

#[derive(Clone, Debug)]
struct MinimalityRow {
    minimum_crossings: usize,
    orbit_key: String,
    reference_id: String,
}

#[derive(Clone, Debug)]
struct MinimalityData {
    bytes: String,
    rows: Vec<MinimalityRow>,
}
#[derive(Clone, Debug)]
struct KnownPrimeEntry {
    name: String,
    code: GaussCode,
}

#[derive(Clone, Debug)]
struct KnownPrimeData {
    bytes: String,
    entries: Vec<KnownPrimeEntry>,
}
fn number(s: &str, name: &str) -> Result<usize, String> {
    s.parse()
        .map_err(|_| format!("{name} must be a nonnegative integer"))
}
fn options(args: &[String]) -> Result<Options, String> {
    if args.len() < 4 {
        return Err("usage: classify FILE DEPTH CROSSINGS [SEED] [OPTIONS], or classifydet FILE EXTRA NODES [inv] [OPTIONS]".into());
    }
    let deterministic = args[0] == "classifydet";
    let mut o = Options {
        input: args[1].clone().into(),
        checkpoint: format!("{}.checkpoint", args[1]).into(),
        output: format!("{}.classified.tsv", args[1]).into(),
        deterministic,
        first: number(&args[2], "depth/extra")?,
        second: number(&args[3], "crossings/nodes")?,
        seed: 88172645463325252,
        involution: false,
        resume: false,
        max_rounds: if deterministic { 1 } else { 100 },
        stall_rounds: if deterministic { 1 } else { 3 },
        max_seconds: None,
        affine_max_size: 8,
        minimality: None,
        rules_budget: 0,
        rules_only: false,
        separations: None,
        complete_through: None,
        migrate_v2: false,
        known_primes: None,
        attach_known_primes: false,
        factor_invariants: None,
        sphere_factor_invariants: None,
        attach_sphere_factors: false,
        sphere: false,
    };
    let mut i = 4;
    if let Some(a) = args.get(i).filter(|a| !a.starts_with("--")) {
        if deterministic {
            if a != "inv" && a != "1" {
                return Err("optional deterministic argument must be inv".into());
            }
            o.involution = true;
        } else {
            o.seed = a.parse().map_err(|_| "seed must be a nonnegative u64")?;
        }
        i += 1;
    }
    while i < args.len() {
        let a = &args[i];
        i += 1;
        if a == "--resume" {
            o.resume = true;
            continue;
        }
        if a == "--migrate-v2" {
            o.migrate_v2 = true;
            continue;
        }
        if a == "--attach-known-primes" {
            o.attach_known_primes = true;
            continue;
        }
        if a == "--attach-sphere-factors" {
            o.attach_sphere_factors = true;
            continue;
        }
        if a == "--involution" {
            o.involution = true;
            continue;
        }
        if a == "--sphere" {
            o.sphere = true;
            continue;
        }
        if a == "--rules-only" {
            o.rules_only = true;
            continue;
        }
        if a == "--consolidate-targets" {
            continue;
        }
        let (key, inline) = a
            .split_once('=')
            .map(|(k, v)| (k, Some(v)))
            .unwrap_or((a.as_str(), None));
        if !matches!(
            key,
            "--max-rounds"
                | "--stall-rounds"
                | "--max-seconds"
                | "--checkpoint"
                | "--output"
                | "--affine-max-size"
                | "--minimality"
                | "--rules-budget"
                | "--separations"
                | "--complete-through"
                | "--known-primes"
                | "--factor-invariants"
                | "--sphere-factor-invariants"
        ) {
            return Err(format!("unknown option: {a}"));
        }
        let value = match inline {
            Some(v) => v,
            None => {
                let v = args
                    .get(i)
                    .ok_or_else(|| format!("missing value for {key}"))?;
                i += 1;
                v
            }
        };
        match key {
            "--max-rounds" => o.max_rounds = number(value, key)?,
            "--stall-rounds" => o.stall_rounds = number(value, key)?,
            "--affine-max-size" => o.affine_max_size = number(value, key)?,
            "--checkpoint" => o.checkpoint = value.into(),
            "--output" => o.output = value.into(),
            "--minimality" => o.minimality = Some(value.into()),
            "--rules-budget" => o.rules_budget = number(value, key)?,
            "--separations" => o.separations = Some(value.into()),
            "--complete-through" => o.complete_through = Some(number(value, key)?),
            "--known-primes" => o.known_primes = Some(value.into()),
            "--factor-invariants" => o.factor_invariants = Some(value.into()),
            "--sphere-factor-invariants" => o.sphere_factor_invariants = Some(value.into()),
            "--max-seconds" => {
                let seconds: f64 = value.parse().map_err(|_| "invalid time budget")?;
                o.max_seconds =
                    Some(Duration::try_from_secs_f64(seconds).map_err(|_| {
                        "time budget must be finite, nonnegative and representable"
                    })?);
            }
            _ => unreachable!(),
        }
    }
    if o.rules_only && o.rules_budget == 0 {
        return Err("--rules-only requires --rules-budget N with N greater than zero".into());
    }
    if o.deterministic && o.rules_budget > 0 {
        return Err("--rules-budget and --rules-only are supported only by classify".into());
    }
    if o.sphere {
        let explicit_affine = args.iter().any(|x| x == "--affine-max-size" || x.starts_with("--affine-max-size="));
        if explicit_affine && o.affine_max_size > 0 { return Err("--affine-max-size is planar and must be zero in spherical mode".into()); }
        if args.iter().any(|x| x == "--rules-budget" || x.starts_with("--rules-budget=")) { return Err("--rules-budget is planar and unavailable in spherical mode".into()); }
        o.affine_max_size = 0;
    }
    if o.sphere_factor_invariants.is_some() && !o.sphere {
        return Err("--sphere-factor-invariants requires --sphere".into());
    }
    if o.attach_sphere_factors && (!o.sphere || !o.resume || o.sphere_factor_invariants.is_none()) {
        return Err("--attach-sphere-factors requires --sphere --resume and --sphere-factor-invariants PATH".into());
    }
    if o.sphere && (o.minimality.is_some() || o.separations.is_some() || o.known_primes.is_some() || o.factor_invariants.is_some() || o.attach_known_primes || o.rules_budget > 0 || o.rules_only) {
        return Err("spherical mode does not support planar minimality, separation, known-prime, factor, or rule sidecars/options".into());
    }
    Ok(o)
}

/// Read and validate the pinned lower-crossing certificate sidecar. The TSV
/// deliberately binds each row to its exact input fields; no polynomial
/// equality is interpreted as diagram equivalence.
fn minimality_data(path: &Path, s: &Snapshot) -> Result<MinimalityData, String> {
    let bytes = fs::read_to_string(path)
        .map_err(|e| format!("minimality sidecar {}: {e}", path.display()))?;
    let mut metadata = BTreeMap::new();
    let mut data_lines = Vec::new();
    let mut saw_header = false;
    for (i, line) in bytes.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        if let Some(comment) = line.strip_prefix('#') {
            if let Some((key, value)) = comment.trim().split_once('=') {
                if metadata
                    .insert(key.trim().to_owned(), value.trim().to_owned())
                    .is_some()
                {
                    return Err(format!(
                        "minimality sidecar line {}: duplicate metadata key",
                        i + 1
                    ));
                }
            }
            continue;
        }
        let fields: Vec<_> = line.split('\t').collect();
        if fields.first() == Some(&"row") {
            if saw_header {
                return Err("minimality sidecar has a repeated row header".into());
            }
            if fields
                != [
                    "row",
                    "gauss_code",
                    "crossing_signs",
                    "exterior_arcs",
                    "partition",
                    "orbit_key",
                    "minimum_crossings",
                ]
            {
                return Err("minimality sidecar has an unsupported row header".into());
            }
            saw_header = true;
            continue;
        }
        if fields.len() == 2 && data_lines.is_empty() {
            if metadata
                .insert(fields[0].to_owned(), fields[1].to_owned())
                .is_some()
            {
                return Err(format!(
                    "minimality sidecar line {}: duplicate metadata key",
                    i + 1
                ));
            }
        } else {
            data_lines.push((i + 1, line.to_owned()));
        }
    }
    if !saw_header {
        return Err("minimality sidecar is missing its row header".into());
    }
    for (key, value) in [
        ("schema", "knotoid-minimality-v1"),
        ("lower_max_crossings", "5"),
        ("symmetry_images", "8"),
        ("polynomial_key", "knotoid-laurent-exact-v1"),
        ("polynomial_engine", "knotoID_cpp-frontier-exact-v1"),
    ] {
        if metadata.get(key).map(String::as_str) != Some(value) {
            return Err(format!("minimality sidecar metadata {key} must be {value}"));
        }
    }
    let reference_id = metadata
        .get("reference_id")
        .filter(|x| x.len() == 64 && x.bytes().all(|b| b.is_ascii_hexdigit()))
        .ok_or("minimality sidecar reference_id must be a 64-character SHA-256 hex digest")?
        .clone();
    if data_lines.len() != s.records.len() {
        return Err(format!(
            "minimality sidecar has {} rows but the checkpoint has {} records",
            data_lines.len(),
            s.records.len()
        ));
    }
    let mut rows = Vec::with_capacity(data_lines.len());
    for (i, (line_no, line)) in data_lines.into_iter().enumerate() {
        let fields: Vec<_> = line.split('\t').collect();
        if fields.len() != 7 {
            return Err(format!(
                "minimality sidecar line {line_no}: expected 7 TSV fields"
            ));
        }
        let row: usize = fields[0]
            .parse()
            .map_err(|_| format!("minimality sidecar line {line_no}: invalid row index"))?;
        if row != i + 1 {
            return Err(format!("minimality sidecar line {line_no}: row indices must be ordered, unique, and start at 1"));
        }
        let record = &s.records[i];
        let expected_gc = fields[1..4].join("\t");
        if expected_gc != record.gc || fields[4] != record.partition {
            return Err(format!("minimality sidecar line {line_no}: diagram or partition does not match input row {row}"));
        }
        let minimum_crossings: usize = fields[6]
            .parse()
            .map_err(|_| format!("minimality sidecar line {line_no}: invalid minimum_crossings"))?;
        if !matches!(minimum_crossings, 0 | 6) {
            return Err(format!(
                "minimality sidecar line {line_no}: minimum_crossings must be 0 or 6"
            ));
        }
        if fields[5].len() != 64 || !fields[5].bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(format!("minimality sidecar line {line_no}: orbit_key must be a 64-character SHA-256 hex digest"));
        }
        if minimum_crossings == 6 && checked_gc(&record.gc)?.signs.len() != 6 {
            return Err(format!("minimality sidecar line {line_no}: six-crossing certificate is bound to a non-six-crossing row"));
        }
        rows.push(MinimalityRow {
            minimum_crossings,
            orbit_key: fields[5].to_owned(),
            reference_id: reference_id.clone(),
        });
    }
    Ok(MinimalityData { bytes, rows })
}
fn checked_gc(s: &str) -> Result<GaussCode, String> {
    if s == "empty_diagram" {
        return Ok(GaussCode {
            crossings: Vec::new(),
            signs: Vec::new(),
            endpoints: vec![0],
        });
    }
    let fields: Vec<_> = s.split('\t').collect();
    if fields.len() != 3 {
        return Err("expected three Gauss-code fields".into());
    }
    let crossings: Vec<i32> = fields[0]
        .split_whitespace()
        .map(|x| x.parse().map_err(|_| "invalid crossing visit".to_owned()))
        .collect::<Result<_, _>>()?;
    let signs: Vec<i32> = fields[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err("invalid crossing sign".to_owned()),
        })
        .collect::<Result<_, _>>()?;
    let endpoints: Vec<i32> = fields[2]
        .split_whitespace()
        .map(|x| x.parse().map_err(|_| "invalid exterior arc".to_owned()))
        .collect::<Result<_, _>>()?;
    let n = signs.len();
    if crossings.len() != 2 * n {
        return Err("crossing visits and signs disagree".into());
    }
    let mut seen = vec![[false; 2]; n + 1];
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(x > 0)] {
            return Err("each crossing must occur once over and once under".into());
        }
        seen[label][usize::from(x > 0)] = true;
    }
    if endpoints.is_empty() || endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n) {
        return Err("invalid exterior arc set".into());
    }
    Ok(GaussCode {
        crossings,
        signs,
        endpoints,
    })
}

fn checked_sphere_gc(visits: &str, signs: &str) -> Result<GaussCode, String> {
    if (visits.trim().is_empty() || visits.trim() == "empty_diagram") && signs.trim().is_empty() {
        return Ok(GaussCode { crossings: Vec::new(), signs: Vec::new(), endpoints: vec![0] });
    }
    let temporary = format!("{visits}\t{signs}\t0");
    let gc = checked_gc(&temporary)?;
    sphere::validate(&gc)?;
    Ok(sphere::canonical(&gc))
}

/// Read a byte-pinned list of externally established prime diagrams. Entries
/// are matched only by exact permitted symmetry orbit, including saved search
/// targets; polynomial values and catalog names never act as match keys.
fn known_prime_data(path: &Path, involution: bool) -> Result<KnownPrimeData, String> {
    let bytes = fs::read_to_string(path)
        .map_err(|e| format!("known-prime sidecar {}: {e}", path.display()))?;
    let mut metadata = BTreeMap::new();
    let mut entries = Vec::new();
    let mut saw_header = false;
    let mut names = BTreeSet::new();
    let mut orbit_names = BTreeMap::<String, String>::new();
    for (line_index, line) in bytes.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        if let Some(comment) = line.strip_prefix('#') {
            let (key, value) = comment
                .trim()
                .split_once('=')
                .ok_or_else(|| format!("known-prime sidecar line {}: malformed metadata", line_index + 1))?;
            if metadata.insert(key.trim().to_owned(), value.trim().to_owned()).is_some() {
                return Err(format!("known-prime sidecar line {}: duplicate metadata key", line_index + 1));
            }
            continue;
        }
        let fields: Vec<_> = line.split('\t').collect();
        if fields.first() == Some(&"name") {
            if saw_header || fields != ["name", "gc1", "gc2", "gc3"] {
                return Err("known-prime sidecar has a repeated or unsupported header".into());
            }
            saw_header = true;
            continue;
        }
        if !saw_header {
            return Err(format!("known-prime sidecar line {} precedes its header", line_index + 1));
        }
        if fields.len() != 4 || fields[0].trim().is_empty() {
            return Err(format!("known-prime sidecar line {}: expected name and three Gauss-code fields", line_index + 1));
        }
        if !names.insert(fields[0].to_owned()) {
            return Err(format!("known-prime sidecar line {}: duplicate catalog name {:?}", line_index + 1, fields[0]));
        }
        let code = checked_gc(&fields[1..].join("\t"))
            .map_err(|e| format!("known-prime sidecar line {}: {e}", line_index + 1))?;
        let key = consolidation::orbit_key(&code, involution);
        if let Some(prior) = orbit_names.insert(key, fields[0].to_owned()) {
            if prior != fields[0] {
                return Err(format!("known-prime catalog names {prior:?} and {:?} occupy the same permitted symmetry orbit", fields[0]));
            }
        }
        entries.push(KnownPrimeEntry { name: fields[0].to_owned(), code });
    }
    if !saw_header {
        return Err("known-prime sidecar is missing its header".into());
    }
    for (key, expected) in [
        ("schema", "knotoid-known-primes-v1"),
        ("catalog_status", "prime"),
        ("scope", "prime_rows_only"),
        ("symmetry_images", "8"),
    ] {
        if metadata.get(key).map(String::as_str) != Some(expected) {
            return Err(format!("known-prime sidecar metadata {key} must be {expected}"));
        }
    }
    if !involution {
        return Err("known-prime catalog matching requires --involution (all eight permitted transformations)".into());
    }
    let _catalog_sha256 = metadata
        .get("catalog_sha256")
        .filter(|x| x.len() == 64 && x.bytes().all(|b| b.is_ascii_hexdigit()))
        .ok_or("known-prime sidecar catalog_sha256 must be a 64-character SHA-256 hex digest")?
        .clone();
    let count: usize = metadata
        .get("entry_count")
        .ok_or("known-prime sidecar is missing entry_count")?
        .parse()
        .map_err(|_| "known-prime sidecar entry_count must be a nonnegative integer")?;
    if count != entries.len() || entries.is_empty() {
        return Err(format!("known-prime sidecar declares {count} entries but contains {}", entries.len()));
    }
    Ok(KnownPrimeData { bytes, entries })
}
fn records(text: &str, o: &Options) -> Result<Vec<Record>, String> {
    text.lines().enumerate().filter(|(_,s)|!s.trim().is_empty()).map(|(i,s)| {
        let c:Vec<_>=s.split('\t').collect();
        if o.sphere {
            if c.len() != 4 && c.len() != 5 {return Err(format!("line {}: spherical input expects visits, signs, arrow polynomial, status; a legacy exterior column may appear between signs and polynomial",i+1));}
            let (gc, partition, old) = if c.len() == 4 {
                (checked_sphere_gc(c[0], c[1]).map_err(|e| format!("line {}: {e}",i+1))?, c[2], c[3])
            } else {
                // A legacy exterior column is accepted only when it is a valid arc list for this code.
                let planar = checked_gc(&format!("{}\t{}\t{}", c[0], c[1], c[2])).map_err(|e|format!("line {}: ambiguous/invalid legacy exterior column: {e}",i+1))?;
                (sphere::canonical(&planar), c[3], c[4])
            };
            if !o.deterministic && gc.signs.len()>o.second {return Err(format!("line {}: crossing cap is below the input crossing count",i+1));}
            let (status,diagnostic)=match old {
                "prime" => ("unresolved","legacy_prime_not_recertified"),
                "candidate_prime"|"unresolved" => ("unresolved","not_searched"),
                "composite"|"not_prime"|"mirror"|"reverse"|"mirror_reverse"|"reduced" => (old,"legacy_status_not_recertified"),
                _ => return Err(format!("line {}: unsupported status {old:?}",i+1)),
            };
            return Ok(Record{gc:gc.format(),partition:partition.to_owned(),status:status.into(),diagnostic:diagnostic.into(),target:String::new(),affine:String::new()});
        }
        if c.len()!=5 && c.len()!=6 {return Err(format!("line {}: expected 5 or 6 columns; generator-only input needs partition and status columns",i+1));}
        let gc=c[..3].join("\t");
        let parsed=checked_gc(&gc).map_err(|e|format!("line {}: {e}",i+1))?;
        if !o.deterministic && parsed.signs.len()>o.second {return Err(format!("line {}: crossing cap is below the input crossing count",i+1));}
        let partition=if c.len()==6 {format!("{}|{}",c[3],c[4])}else{c[3].to_owned()};
        let old=c[c.len()-1];
        let (status,diagnostic)=match old {
            "prime" => ("unresolved","legacy_prime_not_recertified"),
            "candidate_prime"|"unresolved" => ("unresolved","not_searched"),
            "composite"|"not_prime"|"mirror"|"reverse"|"mirror_reverse"|"reduced" => (old,"legacy_status_not_recertified"),
            _ => return Err(format!("line {}: unsupported status {old:?}",i+1)),
        };
        Ok(Record{gc,partition,status:status.into(),diagnostic:diagnostic.into(),target:String::new(),affine:String::new()})
    }).collect()
}
fn expired(d: Option<Instant>) -> bool {
    d.map(|t| Instant::now() >= t).unwrap_or(false)
}
fn base_settings(o: &Options) -> String {
    format!(
        "classifier-v5 mode={} first={} second={} seed={} involution={} affine={} complete_through={:?} W1W2-v1",
        o.deterministic, o.first, o.second, o.seed, o.involution, o.affine_max_size, o.complete_through
    )
}

fn settings_without_consolidation(o: &Options, data: Option<&MinimalityData>) -> String {
    let mut base = base_settings(o);
    if o.sphere { base.push_str("\ntopology=sphere-v1"); }
    if o.rules_budget > 0 {
        base.push_str(&format!("\nrules-v1 budget={}", o.rules_budget));
    }
    let base = match data {
        Some(data) => format!(
            "{base}\nminimality-sidecar-v1-bytes={}\n{}",
            data.bytes.len(),
            data.bytes
        ),
        None => base,
    };
    base
}

fn settings(
    o: &Options,
    data: Option<&MinimalityData>,
    separation_bytes: Option<&str>,
    known_primes: Option<&KnownPrimeData>,
    factor_data: Option<&knotoid::composite::FactorData>,
    sphere_factor_data: Option<&knotoid::sphere_composite::SphereFactorData>,
) -> String {
    let mut base = settings_without_consolidation(o, data);
    if let Some(bytes) = separation_bytes {
        base.push_str(&format!(
            "\nseparations-sidecar-v1-bytes={}\n{}",
            bytes.len(),
            bytes
        ));
    }
    if let Some(data) = known_primes {
        base.push_str(&format!(
            "\nknown-primes-sidecar-v1-bytes={}\n{}",
            data.bytes.len(), data.bytes
        ));
    }
    if let Some(data) = factor_data {
        base.push_str(&format!("\nfactor-invariants-sidecar-v1-bytes={}\n{}", data.bytes.len(), data.bytes));
    }
    if let Some(data) = sphere_factor_data {
        base.push_str(&format!("\nsphere-factor-invariants-sidecar-v1-bytes={}\n{}", data.bytes.len(), data.bytes));
    }
    base
}

fn legacy_v3_settings(
    o: &Options,
    data: Option<&MinimalityData>,
    separation_bytes: Option<&str>,
) -> String {
    let mut base = format!(
        "classifier-v3 mode={} first={} second={} seed={} involution={} affine={} W1W2-v1",
        o.deterministic, o.first, o.second, o.seed, o.involution, o.affine_max_size
    );
    if o.rules_budget > 0 {
        base.push_str(&format!("\nrules-v1 budget={}", o.rules_budget));
    }
    if let Some(data) = data {
        base.push_str(&format!(
            "\nminimality-sidecar-v1-bytes={}\n{}",
            data.bytes.len(),
            data.bytes
        ));
    }
    if let Some(bytes) = separation_bytes {
        if o.involution && data.is_some() {
            base.push_str("\nconsolidation-v1 targets=operational-saved-search symmetry_images=8");
        }
        base.push_str(&format!(
            "\nseparations-sidecar-v1-bytes={}\n{}",
            bytes.len(),
            bytes
        ));
    }
    base
}

/// Check the permitted zero-move images before entering the bounded template
/// search. The rule engine still handles paths with actual move applications.
fn rules_symmetry_target(gc: &GaussCode, involution: bool) -> Option<(GaussCode, &'static str)> {
    let mut images = vec![
        ("identity", gc.clone()),
        ("mirror", mirror(gc)),
        ("reverse", reverse_direction(gc)),
        ("reverse_mirror", reverse_direction(&mirror(gc))),
    ];
    if involution {
        let sym = change_sign(gc);
        let ms = mir_sym(gc);
        images.extend([
            ("change_sign", sym.clone()),
            ("reverse_change_sign", reverse_direction(&sym)),
            ("mir_sym", ms.clone()),
            ("reverse_mir_sym", reverse_direction(&ms)),
        ]);
    }
    images
        .into_iter()
        .find(|(_, image)| compare_gc(image, gc) == 1)
        .map(|(transform, image)| (image, transform))
}

#[derive(Clone, Debug)]
struct ConsolidatedState {
    classes: Vec<Class>,
    class_inequalities: BTreeSet<(usize, usize)>,
    statuses: Vec<String>,
    /// Composite classes with a pinned factor certificate.
    composite: Vec<bool>,
    uncertain_composite: Vec<bool>,
    composite_witnesses: Vec<Option<String>>,
    competitor_counts: Vec<usize>,
    remaining_comparisons: usize,
    known_prime_names: Vec<Option<String>>,
}

fn class_needs_search(
    state: &ConsolidatedState,
    i: usize,
    complete_through: Option<usize>,
) -> bool {
    if state.known_prime_names[i].is_some() {
        return false;
    }
    if state.statuses[i] == "not_prime" {
        return false;
    }
    if state.uncertain_composite[i] {
        return true;
    }
    if state.composite[i] {
        return state.competitor_counts[i] > 0;
    }
    if state.statuses[i] == "unresolved" {
        return true;
    }
    if !matches!(
        state.statuses[i].as_str(),
        "minimal_singleton" | "separated_representative"
    ) {
        return false;
    }
    let class = &state.classes[i];
    if complete_through.is_some_and(|n| class.representative.signs.len() <= n) {
        return false;
    }
    class.minimum_crossings == 0 || class.minimum_crossings > class.representative.signs.len()
}

fn dsu_root(parent: &mut [usize], x: usize) -> usize {
    if parent[x] != x {
        parent[x] = dsu_root(parent, parent[x]);
    }
    parent[x]
}
fn dsu_join(parent: &mut [usize], a: usize, b: usize) {
    let (a, b) = (dsu_root(parent, a), dsu_root(parent, b));
    if a != b {
        parent[b] = a;
    }
}

const COMPOSITE_SCREEN_MARKER: &str = "certified_composite_v2=positive";
const UNCERTAIN_COMPOSITE_MARKER: &str = "composite_screen_uncertified_positive";
const SPHERE_COMPOSITE_SCREEN_MARKER: &str = "sphere_certified_composite_v1=positive";
const SPHERE_COMPOSITE_WITNESS_PREFIX: &str = "sphere_composite_witness_v1=";

fn has_composite_screen_marker_in(diagnostic: &str, sphere: bool) -> bool {
    let marker = if sphere { SPHERE_COMPOSITE_SCREEN_MARKER } else { COMPOSITE_SCREEN_MARKER };
    diagnostic
        .split(';')
        .map(str::trim)
        .any(|token| token == marker)
}

fn has_composite_screen_marker(diagnostic: &str) -> bool {
    has_composite_screen_marker_in(diagnostic, false)
}

fn composite_witness(diagnostic: &str, sphere: bool) -> Option<String> {
    let prefix = if sphere { SPHERE_COMPOSITE_WITNESS_PREFIX } else { "composite_witness=" };
    diagnostic.split(';').map(str::trim).find(|token| token.starts_with(prefix)).map(str::to_owned)
}

fn diagnostic_without_composite_marker(diagnostic: &str) -> String {
    diagnostic
        .split(';')
        .map(str::trim)
        .filter(|token| *token != COMPOSITE_SCREEN_MARKER && *token != UNCERTAIN_COMPOSITE_MARKER && *token != SPHERE_COMPOSITE_SCREEN_MARKER && !token.starts_with("composite_witness=") && !token.starts_with(SPHERE_COMPOSITE_WITNESS_PREFIX))
        .collect::<Vec<_>>()
        .join("; ")
}

fn diagnostic_without_known_prime_note(diagnostic: &str) -> String {
    diagnostic
        .split(';')
        .map(str::trim)
        .filter(|token| !token.starts_with("known_prime_catalog_entry="))
        .collect::<Vec<_>>()
        .join("; ")
}

fn update_diagnostic(record: &mut Record, annotation: &str, add: bool) -> Result<(), String> {
    let history = consolidation::target_history_from_diagnostic(&record.diagnostic)?;
    let base = consolidation::diagnostic_without_history(&record.diagnostic)
        .split(';').map(str::trim)
        .filter(|token| if annotation == UNCERTAIN_COMPOSITE_MARKER { *token != UNCERTAIN_COMPOSITE_MARKER } else { !token.starts_with("composite_witness=") && !token.starts_with(SPHERE_COMPOSITE_WITNESS_PREFIX) })
        .collect::<Vec<_>>().join("; ");
    let base = if add && !annotation.is_empty() {
        if base.is_empty() { annotation.to_owned() } else { format!("{base}; {annotation}") }
    } else { base };
    record.diagnostic = consolidation::attach_target_history(&base, &history);
    Ok(())
}

fn consolidated_state(
    s: &Snapshot,
    data: &MinimalityData,
    separations: &knotoid::separations::SeparationSet,
    involution: bool,
    known_primes: Option<&KnownPrimeData>,
) -> Result<ConsolidatedState, String> {
    consolidated_state_in(s, data, separations, involution, known_primes, consolidation::Topology::Plane)
}

fn consolidated_state_in(
    s: &Snapshot,
    data: &MinimalityData,
    separations: &knotoid::separations::SeparationSet,
    involution: bool,
    known_primes: Option<&KnownPrimeData>,
    topology: consolidation::Topology,
) -> Result<ConsolidatedState, String> {
    let mut partition_labels: Vec<String> = s.records.iter().map(|r| r.partition.clone()).collect();
    partition_labels.sort();
    partition_labels.dedup();
    let partition_ids: BTreeMap<String, usize> = partition_labels
        .iter()
        .cloned()
        .enumerate()
        .map(|(i, k)| (k, i))
        .collect();
    let mut partition_parent: Vec<usize> = (0..partition_labels.len()).collect();
    let mut diagram_partition = BTreeMap::<String, usize>::new();
    for record in &s.records {
        let part = partition_ids[&record.partition];
        let mut nodes = vec![checked_gc(&record.gc).map_err(|e| format!("source diagram: {e}"))?];
        nodes.extend(consolidation::target_history_from_diagnostic(
            &record.diagnostic,
        )?);
        if !record.target.is_empty() {
            nodes.push(checked_gc(&record.target)?);
        }
        for node in nodes {
            let key = consolidation::orbit_key_in(&node, involution, topology);
            if let Some(&other_part) = diagram_partition.get(&key) {
                dsu_join(&mut partition_parent, part, other_part);
            } else {
                diagram_partition.insert(key, part);
            }
        }
    }
    let canonical_partitions: Vec<String> = partition_labels
        .iter()
        .enumerate()
        .map(|(i, _)| {
            let root = dsu_root(&mut partition_parent, i);
            partition_labels[root].clone()
        })
        .collect();
    let rows = s.records.iter().enumerate().map(|(i, record)| {
        if !matches!(record.status.as_str(), "unresolved" | "reduced" | "minimal_singleton" | "candidate_prime" | "composite" | "prime" | "not_prime" | "mirror" | "reverse" | "mirror_reverse"
            | "consolidated_alias" | "below_frontier" | "separated_representative") {
            return Err(format!("--consolidate-targets cannot import row {} with preexisting status {:?}; only unresolved/reduced search evidence is accepted", i + 1, record.status));
        }
        let source = checked_gc(&record.gc).map_err(|e| format!("row {}: {e}", i + 1))?;
        let mut targets = consolidation::target_history_from_diagnostic(&record.diagnostic)
            .map_err(|e| format!("row {} target history: {e}", i + 1))?;
        if !record.target.is_empty() {
            targets.push(checked_gc(&record.target).map_err(|e| format!("row {} target: {e}", i + 1))?);
        }
        let mut unique_targets = BTreeMap::new();
        for target in targets {
            checked_gc(&target.format()).map_err(|e| format!("row {} historical target: {e}", i + 1))?;
            unique_targets.entry(target.format()).or_insert(target);
        }
        Ok(RowEvidence {
            row: i + 1,
            source,
            targets: unique_targets.into_values().collect(),
            affine: record.affine.clone(),
            orbit_key: if !data.bytes.is_empty() {
                data.rows[i].orbit_key.clone()
            } else {
                canonical_partitions[partition_ids[&record.partition]].clone()
            },
            authoritative_orbit: !data.bytes.is_empty(),
            minimum_crossings: data.rows[i].minimum_crossings,
        })
    }).collect::<Result<Vec<_>, String>>()?;
    if !data.bytes.is_empty() {
        let mut sidecar_by_partition = BTreeMap::<&str, (&str, usize)>::new();
        for row in &rows {
            let partition = s.records[row.row - 1].partition.as_str();
            if let Some((key, prior_row)) = sidecar_by_partition.get(partition) {
                if *key != row.orbit_key {
                    return Err(format!("pinned minimality orbit keys disagree within input partition at rows {} and {}", prior_row, row.row));
                }
            } else {
                sidecar_by_partition.insert(partition, (&row.orbit_key, row.row));
            }
        }
    }
    let mut minimum_by_orbit: BTreeMap<&str, (usize, usize)> = BTreeMap::new();
    for row in &rows {
        if let Some((prior, prior_row)) = minimum_by_orbit.get(row.orbit_key.as_str()) {
            if *prior > 0 && row.minimum_crossings > 0 && *prior != row.minimum_crossings {
                return Err(format!(
                    "polynomial orbit has inconsistent lower-crossing certifications at source rows {} and {}",
                    prior_row, row.row
                ));
            }
        } else {
            minimum_by_orbit.insert(row.orbit_key.as_str(), (row.minimum_crossings, row.row));
        }
    }
    let classes = consolidation::build_classes_in(&rows, involution, topology)?;
    let known_orbits: BTreeMap<String, String> = known_primes
        .into_iter()
        .flat_map(|data| data.entries.iter())
        .map(|entry| (consolidation::orbit_key_in(&entry.code, involution, topology), entry.name.clone()))
        .collect();
    let known_prime_names: Vec<Option<String>> = classes
        .iter()
        .map(|class| {
            let names = class
                .members
                .iter()
                .flat_map(|&member| {
                    std::iter::once(&rows[member].source).chain(rows[member].targets.iter())
                })
                .filter_map(|node| {
                    known_orbits
                    .get(&consolidation::orbit_key_in(node, involution, topology))
                        .cloned()
                })
                .collect::<BTreeSet<_>>();
            if class.representative.crossings.is_empty() && !names.is_empty() {
                return Err(format!(
                    "known-prime entry contradicts a reduction to the crossing-free diagram in component led by row {}",
                    class.leader + 1
                ));
            }
            if names.len() > 1 {
                return Err(format!(
                    "component led by row {} matches multiple distinct known prime catalog classes: {}",
                    class.leader + 1,
                    names.into_iter().collect::<Vec<_>>().join(", ")
                ));
            }
            Ok(names.into_iter().next())
        })
        .collect::<Result<_, String>>()?;
    for class in &classes {
        let rep = &class.representative;
        if topology == consolidation::Topology::Plane && !rep.crossings.is_empty() && sign_outside(rep, &regions(&build_pd(rep))).is_empty() {
            return Err(format!(
                "consolidated representative from row {} has no traced designated exterior face",
                class.representative_row + 1
            ));
        }
    }
    let row_edges = separations
        .entries
        .iter()
        .map(|edge| (edge.left_row - 1, edge.right_row - 1))
        .collect::<Vec<_>>();
    let class_inequalities = consolidation::class_separations(&classes, rows.len(), &row_edges)?;
    let mut groups: BTreeMap<&str, Vec<usize>> = BTreeMap::new();
    for (i, class) in classes.iter().enumerate() {
        groups.entry(class.orbit_key.as_str()).or_default().push(i);
    }
    let mut statuses = vec![String::new(); classes.len()];
    let mut composite = vec![false; classes.len()];
    let mut uncertain_composite = vec![false; classes.len()];
    let mut composite_witnesses = vec![None; classes.len()];
    let mut competitor_counts = vec![0; classes.len()];
    for i in 0..classes.len() {
        let class = &classes[i];
        let competitors: Vec<usize> = groups
            .get(class.orbit_key.as_str())
            .into_iter()
            .flatten()
            .copied()
            .filter(|&j| j != i)
            .collect();
        competitor_counts[i] = competitors.len();
        if known_prime_names[i].is_some() {
            statuses[i] = "known_prime".into();
            continue;
        }
        if class.representative.crossings.is_empty() {
            statuses[i] = "not_prime".into();
            continue;
        }
        if competitors.is_empty() {
            statuses[i] = "minimal_singleton".into();
            continue;
        }
        let all_separated = !competitors.is_empty()
            && competitors.iter().all(|&j| {
                let edge = (i.min(j), i.max(j));
                class_inequalities.contains(&edge)
                    || class
                        .affine
                        .as_ref()
                        .zip(classes[j].affine.as_ref())
                        .is_some_and(|(a, b)| a != b)
            });
        if all_separated {
            statuses[i] = "separated_representative".into();
        } else {
            statuses[i] = "unresolved".into();
        }
    }
    let mut remaining_comparisons = 0usize;
    for ids in groups.values() {
        for (position, &i) in ids.iter().enumerate() {
            for &j in &ids[(position + 1)..] {
                let unequal_affine = classes[i]
                    .affine
                    .as_ref()
                    .zip(classes[j].affine.as_ref())
                    .is_some_and(|(a, b)| a != b);
                if !class_inequalities.contains(&(i.min(j), i.max(j))) && !unequal_affine {
                    remaining_comparisons += 1;
                }
            }
        }
    }
    // A saved positive marker is durable across representative changes. A
    // legacy `composite` status alone is not trusted; current representatives
    // are screened again below.
    for (i, class) in classes.iter().enumerate() {
        composite[i] = class
            .members
            .iter()
            .any(|&member| has_composite_screen_marker_in(&s.records[member].diagnostic, topology == consolidation::Topology::Sphere));
        composite_witnesses[i] = class.members.iter().find_map(|&member| composite_witness(&s.records[member].diagnostic, topology == consolidation::Topology::Sphere));
    }
    Ok(ConsolidatedState {
        classes,
        class_inequalities,
        statuses,
        composite,
        uncertain_composite,
        composite_witnesses,
        competitor_counts,
        remaining_comparisons,
        known_prime_names,
    })
}

/// Certify positive screen results with the pinned factor-invariant sidecar.
/// The legacy predicate only records uncertainty and never freezes a class.
fn screen_consolidated_composites(
    s: &mut Snapshot,
    state: &mut ConsolidatedState,
    factor_data: Option<&knotoid::composite::FactorData>,
) -> Result<(), String> {
    screen_consolidated_composites_in(s, state, factor_data, None, false)
}

fn screen_consolidated_composites_in(
    s: &mut Snapshot,
    state: &mut ConsolidatedState,
    factor_data: Option<&knotoid::composite::FactorData>,
    sphere_factor_data: Option<&knotoid::sphere_composite::SphereFactorData>,
    sphere: bool,
) -> Result<(), String> {
    if sphere && factor_data.is_some() { return Err("planar factor data cannot be used in spherical mode".into()); }
    if !sphere && sphere_factor_data.is_some() { return Err("spherical factor data cannot be used in planar mode".into()); }
    for (i, class) in state.classes.iter().enumerate() {
        state.uncertain_composite[i] = false;
        if state.composite[i] && (if sphere { sphere_factor_data.is_none() || state.composite_witnesses[i].is_none() } else { factor_data.is_none() || state.composite_witnesses[i].is_none() }) {
            state.composite[i] = false;
        }
        if sphere {
            if !state.composite[i] {
                if let Some(data) = sphere_factor_data {
                    let mut nodes: BTreeMap<String, GaussCode> = class.target_history.iter().cloned().map(|g| (g.format(), g)).collect();
                    nodes.insert(class.representative.format(), class.representative.clone());
                    for &member in &class.members {
                        let g = checked_gc(&s.records[member].gc)?;
                        nodes.insert(g.format(), g);
                    }
                    for gc in nodes.into_values() {
                        if let Some(w) = knotoid::sphere_composite::certified_sphere_composite(&gc, data)? {
                            let encode = |x: &str| x.as_bytes().iter().map(|b| format!("{b:02x}")).collect::<String>();
                            let note = format!("{SPHERE_COMPOSITE_WITNESS_PREFIX}kind={}:cut_start={}:cut_end={}:cut={}:source={}:a={}:b={}:akey={}:bkey={}",
                                w.kind, w.cut_start, w.cut_end, w.cut, encode(&w.source_key), encode(&w.factor_a.format()), encode(&w.factor_b.format()), encode(&w.factor_a_arrow_key), encode(&w.factor_b_arrow_key));
                            state.composite[i] = true;
                            state.composite_witnesses[i] = Some(note.clone());
                            for &member in &class.members { update_diagnostic(&mut s.records[member], &note, true)?; }
                            break;
                        }
                    }
                }
            }
            if state.composite[i] {
                state.statuses[i] = "composite".into();
                for &member in &class.members {
                    let prior = consolidation::diagnostic_without_history(&s.records[member].diagnostic).to_owned();
                    let mut diagnostic = if has_composite_screen_marker_in(&prior, true) { prior } else if prior.is_empty() { SPHERE_COMPOSITE_SCREEN_MARKER.to_owned() } else { format!("{prior}; {SPHERE_COMPOSITE_SCREEN_MARKER}") };
                    if let Some(w) = &state.composite_witnesses[i] { if !diagnostic.split(';').any(|x| x.trim() == w) { diagnostic.push_str("; "); diagnostic.push_str(w); } }
                    let history = consolidation::target_history_from_diagnostic(&s.records[member].diagnostic)?;
                    s.records[member].diagnostic = consolidation::attach_target_history(&diagnostic, &history);
                }
            }
            continue;
        }
        if !state.composite[i] {
            let gc = &class.representative;
            if !gc.crossings.is_empty() {
                let regs = regions(&build_pd(gc));
                if sign_outside(gc, &regs).is_empty() {
                    return Err(format!("consolidated representative from row {} has no traced designated exterior face", class.representative_row + 1));
                }
                let syntactic_positive = is_composite(gc, &regs);
                if let Some(data) = factor_data {
                    if let Some(witness) = knotoid::composite::certified_composite(gc, data)? {
                        state.composite[i] = true;
                        let note = format!("composite_witness={}:{}:{}:{}:{}:{}", escaped(&gc.format()), witness.kind, witness.cut_start, witness.cut_end, escaped(&witness.factor_a.format()), escaped(&witness.factor_b.format()));
                        state.composite_witnesses[i] = Some(note.clone());
                        for &member in &class.members { update_diagnostic(&mut s.records[member], &note, true)?; }
                } else { state.uncertain_composite[i] = syntactic_positive; }
                } else { state.uncertain_composite[i] = syntactic_positive; }
            }
        }
        if state.composite[i] {
            if let Some(name) = &state.known_prime_names[i] {
                return Err(format!(
                    "known prime catalog entry {name:?} matches component led by row {} but the existing composite screen is positive",
                    class.leader + 1
                ));
            }
            state.statuses[i] = "composite".into();
            for &member in &class.members {
                let prior =
                    consolidation::diagnostic_without_history(&s.records[member].diagnostic)
                        .to_owned();
                let mut diagnostic = if has_composite_screen_marker(&prior) {
                    prior
                } else if prior.is_empty() {
                    COMPOSITE_SCREEN_MARKER.to_owned()
                } else {
                    format!("{prior}; {COMPOSITE_SCREEN_MARKER}")
                };
                if let Some(witness) = &state.composite_witnesses[i] {
                    if !diagnostic.split(';').any(|token| token.trim() == witness) { diagnostic.push_str("; "); diagnostic.push_str(witness); }
                }
                let history =
                    consolidation::target_history_from_diagnostic(&s.records[member].diagnostic)?;
                s.records[member].diagnostic =
                    consolidation::attach_target_history(&diagnostic, &history);
            }
        }
        for &member in &class.members {
            update_diagnostic(&mut s.records[member], UNCERTAIN_COMPOSITE_MARKER, state.uncertain_composite[i])?;
        }
    }
    Ok(())
}

fn apply_consolidated_statuses(
    s: &mut Snapshot,
    state: &ConsolidatedState,
    complete_through: Option<usize>,
) {
    apply_consolidated_statuses_in(s, state, complete_through, false)
}

fn apply_consolidated_statuses_in(
    s: &mut Snapshot,
    state: &ConsolidatedState,
    complete_through: Option<usize>,
    sphere: bool,
) {
    for (i, class) in state.classes.iter().enumerate() {
        for &member in &class.members {
            if state.composite[i] {
                s.records[member].status = "composite".into();
            } else if member == class.leader {
                let complete =
                    complete_through.is_some_and(|n| class.representative.signs.len() <= n);
                let selected = !sphere && complete
                    && !state.uncertain_composite[i]
                    && matches!(
                        state.statuses[i].as_str(),
                        "minimal_singleton" | "separated_representative"
                    );
                s.records[member].status = if state.known_prime_names[i].is_some() || selected {
                    "prime".into()
                } else if sphere && matches!(state.statuses[i].as_str(), "minimal_singleton" | "separated_representative") {
                    "candidate_prime".into()
                } else {
                    state.statuses[i].clone()
                };
            } else {
                s.records[member].status = "consolidated_alias".into();
            }
            if member == class.leader || state.composite[i] {
                let prior = s.records[member].diagnostic.clone();
                let prior = diagnostic_without_composite_marker(
                    consolidation::diagnostic_without_history(&prior),
                );
                let prior = diagnostic_without_known_prime_note(&prior);
                let saved_search = prior
                    .split_once("; prior_search=")
                    .map(|(_, x)| x.to_owned())
                    .or_else(|| (!prior.is_empty()).then(|| escaped(&prior)))
                    .or_else(|| prior.strip_prefix("consolidated_search:").map(escaped))
                    .or_else(|| {
                        prior
                            .strip_prefix("consolidated_saved_search_target;")
                            .map(escaped)
                    });
                let search_note = saved_search
                    .map(|x| format!("; prior_search={x}"))
                    .unwrap_or_default();
                let known_prime_note = state.known_prime_names[i]
                    .as_ref()
                    .map(|name| format!("; known_prime_catalog_entry={}", escaped(name)))
                    .unwrap_or_default();
                let class_status = if sphere && matches!(state.statuses[i].as_str(), "minimal_singleton" | "separated_representative") { "candidate_prime" } else { state.statuses[i].as_str() };
                let diagnostic = format!(
                    "{}; class_status={}; leader_row={}; member_count={}; representative_row={}; representative_kind={}; representative={}; source_row={}; source_gc={}{}{}{}",
                    if state.composite[i] { "consolidated_composite_class" } else { "consolidated_class" },
                    if state.composite[i] { "composite" } else { class_status },
                    class.leader + 1,
                    class.members.len(),
                    class.representative_row + 1,
                    class.representative_kind,
                    escaped(&class.representative.format()),
                    member + 1,
                    escaped(&s.records[member].gc),
                    search_note,
                    String::new(),
                    known_prime_note,
                );
                let marker = if sphere { SPHERE_COMPOSITE_SCREEN_MARKER } else { COMPOSITE_SCREEN_MARKER };
                let diagnostic = if state.composite[i] {
                    format!("{diagnostic}; {marker}{}", state.composite_witnesses[i].as_ref().map(|w| format!("; {w}")).unwrap_or_default())
                } else if state.uncertain_composite[i] {
                    format!("{diagnostic}; {UNCERTAIN_COMPOSITE_MARKER}")
                } else { diagnostic };
                s.records[member].diagnostic =
                    consolidation::attach_target_history(&diagnostic, &class.target_history);
            } else {
                let diagnostic = format!(
                    "consolidated_alias; leader_row={}; class_status={}; representative_row={}; representative_kind={}; source_row={}; source_gc={}",
                    class.leader + 1,
                    state.statuses[i],
                    class.representative_row + 1,
                    class.representative_kind,
                    member + 1,
                    escaped(&s.records[member].gc),
                );
                let marker = if sphere { SPHERE_COMPOSITE_SCREEN_MARKER } else { COMPOSITE_SCREEN_MARKER };
                let diagnostic = if state.composite[i] {
                    format!("{diagnostic}; {marker}{}", state.composite_witnesses[i].as_ref().map(|w| format!("; {w}")).unwrap_or_default())
                } else if state.uncertain_composite[i] {
                    format!("{diagnostic}; {UNCERTAIN_COMPOSITE_MARKER}")
                } else { diagnostic };
                s.records[member].diagnostic =
                    consolidation::attach_target_history(&diagnostic, &class.target_history);
            }
        }
    }
}

fn propagate_component_target(
    s: &mut Snapshot,
    class: &Class,
    target: &GaussCode,
    involution: bool,
) -> Result<(), String> {
    propagate_component_target_in(s, class, target, involution, false)
}

fn propagate_component_target_in(
    s: &mut Snapshot,
    class: &Class,
    target: &GaussCode,
    involution: bool,
    sphere: bool,
) -> Result<(), String> {
    let mut history: BTreeMap<String, GaussCode> = class.target_history.iter().cloned().map(|gc| (gc.format(), gc)).collect();
    history.insert(target.format(), target.clone());
    let reduced = if sphere { sphere::greedy_decreasing(target)? } else { knotoid::simplify::greedy_decreasing(target)? };
    if class.minimum_crossings > 0 && reduced.signs.len() < class.minimum_crossings {
        return Err(format!("component led by row {}: greedy reduction target contradicts its pinned minimum certificate", class.leader + 1));
    }
    history.insert(reduced.format(), reduced.clone());
    let target = &reduced;
    let topology = if sphere { consolidation::Topology::Sphere } else { consolidation::Topology::Plane };
    let representative = consolidation::symmetry_images_in(target, involution, topology)
        .into_iter()
        .map(|(_, g)| g)
        .min_by(|a, b| match compare_gc(a, b) {
            1 => std::cmp::Ordering::Less,
            -1 => std::cmp::Ordering::Greater,
            _ => a.format().cmp(&b.format()),
        })
        .expect("identity image exists");
    history.insert(representative.format(), representative.clone());
    let history = history.into_values().collect::<Vec<_>>();
    let certified = class.members.iter().any(|&member| has_composite_screen_marker_in(&s.records[member].diagnostic, sphere));
    let witness = class.members.iter().find_map(|&member| composite_witness(&s.records[member].diagnostic, sphere));
    for &member in &class.members {
        s.records[member].target = representative.format();
        let mut diagnostic = format!(
            "consolidated_saved_search_target; transitive_component_evidence; leader_row={}; search_target={}",
            class.leader + 1,
            escaped(&representative.format()),
        );
        if certified {
            let marker = if sphere { SPHERE_COMPOSITE_SCREEN_MARKER } else { COMPOSITE_SCREEN_MARKER };
            diagnostic.push_str(&format!("; {marker}"));
            if let Some(witness) = &witness {
                diagnostic.push_str("; "); diagnostic.push_str(witness);
            }
        }
        s.records[member].diagnostic = consolidation::attach_target_history(&diagnostic, &history);
    }
    Ok(())
}

fn apply_component_rules(
    s: &mut Snapshot,
    state: &ConsolidatedState,
    o: &Options,
    deadline: Option<Instant>,
) -> Result<bool, String> {
    if o.rules_budget == 0 {
        return Ok(false);
    }
    let mut found = false;
    for (class_index, class) in state.classes.clone().into_iter().enumerate() {
        if expired(deadline) {
            break;
        }
        if state.known_prime_names[class_index].is_some() {
            continue;
        }
        if state.composite[class_index] {
            continue;
        }
        let gc = class.representative.clone();
        if let Some((target, transform)) = rules_symmetry_target(&gc, o.involution) {
            if class.minimum_crossings > 0 && target.signs.len() < class.minimum_crossings {
                return Err(format!("component led by row {}: symmetry rule target contradicts its pinned minimum certificate", class.leader + 1));
            }
            propagate_component_target(s, &class, &target, o.involution)?;
            set_component_diagnostic(
                s,
                &class,
                format!("rules_symmetry_reduction; target_transform={transform}; applications=0"),
            )?;
            found = true;
            continue;
        }
        let result = rules::run_rules(&gc, o.second, o.rules_budget, o.involution, deadline);
        match result.outcome {
            rules::RulesOutcome::Reduced {
                target,
                target_transform,
                template,
                ..
            } => {
                if class.minimum_crossings > 0 && target.signs.len() < class.minimum_crossings {
                    return Err(format!("component led by row {}: rule target contradicts its pinned minimum certificate", class.leader + 1));
                }
                propagate_component_target(s, &class, &target, o.involution)?;
                set_component_diagnostic(s, &class, format!("rules_reduction_found; template={template}; target_transform={target_transform}; applications={}", result.applications))?;
                found = true;
            }
            rules::RulesOutcome::NoTemplateMatch => set_component_diagnostic(
                s,
                &class,
                format!(
                    "rules_no_template_match; applications={}",
                    result.applications
                ),
            )?,
            rules::RulesOutcome::ApplicationBudgetExceeded => set_component_diagnostic(
                s,
                &class,
                format!(
                    "rules_application_budget_exceeded; applications={}",
                    result.applications
                ),
            )?,
            rules::RulesOutcome::TimeBudgetExceeded => set_component_diagnostic(
                s,
                &class,
                format!(
                    "rules_time_budget_exceeded; applications={}",
                    result.applications
                ),
            )?,
        }
    }
    Ok(found)
}

fn set_component_diagnostic(
    s: &mut Snapshot,
    class: &Class,
    diagnostic: String,
) -> Result<(), String> {
    set_component_diagnostic_in(s, class, diagnostic, false)
}

fn set_component_diagnostic_in(
    s: &mut Snapshot,
    class: &Class,
    diagnostic: String,
    sphere: bool,
) -> Result<(), String> {
    let certified = class.members.iter().any(|&member| has_composite_screen_marker_in(&s.records[member].diagnostic, sphere));
    let witness = class.members.iter().find_map(|&member| composite_witness(&s.records[member].diagnostic, sphere));
    let mut history: BTreeMap<String, GaussCode> = class
        .target_history
        .iter()
        .cloned()
        .map(|gc| (gc.format(), gc))
        .collect();
    for &member in &class.members {
        for gc in consolidation::target_history_from_diagnostic(&s.records[member].diagnostic)? {
            history.insert(gc.format(), gc);
        }
        if !s.records[member].target.is_empty() {
            let gc = checked_gc(&s.records[member].target)?;
            history.insert(gc.format(), gc);
        }
    }
    let diagnostic = if certified {
        format!("{diagnostic}; {}{}", if sphere { SPHERE_COMPOSITE_SCREEN_MARKER } else { COMPOSITE_SCREEN_MARKER }, witness.as_ref().map(|w| format!("; {w}")).unwrap_or_default())
    } else { diagnostic };
    s.records[class.leader].diagnostic = consolidation::attach_target_history(
        &diagnostic,
        &history.into_values().collect::<Vec<_>>(),
    );
    Ok(())
}

/// Fill only missing class signatures, with the configured bound applied to
/// the number of distinct six-crossing components rather than source aliases.
fn affine_refine_consolidated(
    s: &mut Snapshot,
    state: &ConsolidatedState,
    max_size: usize,
    involution: bool,
    deadline: Option<Instant>,
) -> Result<bool, String> {
    if max_size < 2 {
        return Ok(false);
    }
    let mut groups: BTreeMap<&str, Vec<usize>> = BTreeMap::new();
    for (i, class) in state.classes.iter().enumerate() {
        groups.entry(class.orbit_key.as_str()).or_default().push(i);
    }
    let mut changed = false;
    for ids in groups
        .values()
        .filter(|ids| ids.len() >= 2 && ids.len() <= max_size)
    {
        for &class_index in ids {
            if expired(deadline) {
                return Ok(changed);
            }
            let class = &state.classes[class_index];
            if class.affine.is_some() {
                continue;
            }
            let values = affine::orbit_signature(&class.representative, involution)
                .map_err(|e| format!("consolidated leader row {}: {e}", class.leader + 1))?;
            let signature = values
                .iter()
                .map(|(a, b)| format!("{}|{}", a.encode(), b.encode()))
                .collect::<Vec<_>>()
                .join("/");
            if s.records[class.leader].affine != signature {
                s.records[class.leader].affine = signature;
                changed = true;
            }
        }
    }
    Ok(changed)
}

fn preserve_migration_checkpoint(path: &Path) -> Result<PathBuf, String> {
    preserve_checkpoint_as(path, "pre_v2_migration")
}

fn preserve_checkpoint_as(path: &Path, suffix: &str) -> Result<PathBuf, String> {
    let backup = PathBuf::from(format!("{}.{suffix}", path.display()));
    let original = fs::read(path).map_err(|e| format!("read migration checkpoint: {e}"))?;
    if backup.exists() {
        let saved = fs::read(&backup).map_err(|e| format!("read preserved checkpoint: {e}"))?;
        if saved != original {
            return Err(format!(
                "preserved pre-consolidation checkpoint {} exists but differs",
                backup.display()
            ));
        }
    } else {
        atomic_write(&backup, |out| out.write_all(&original))?;
        if fs::read(&backup).map_err(|e| e.to_string())? != original {
            return Err("pre-consolidation checkpoint copy failed exact-byte verification".into());
        }
    }
    Ok(backup)
}

fn run_consolidated(
    mut s: Snapshot,
    o: &Options,
    minimality: &MinimalityData,
    separations: &knotoid::separations::SeparationSet,
    known_primes: Option<&KnownPrimeData>,
    factor_data: Option<&knotoid::composite::FactorData>,
    sphere_factor_data: Option<&knotoid::sphere_composite::SphereFactorData>,
    deadline: Option<Instant>,
) -> Result<(), String> {
    let topology = if o.sphere { consolidation::Topology::Sphere } else { consolidation::Topology::Plane };
    let save = |snapshot: &Snapshot| {
        checkpoint::save(&o.checkpoint, snapshot).map_err(|e| format!("checkpoint: {e}"))
    };
    let mut state = consolidated_state_in(&s, minimality, separations, o.involution, known_primes, topology)?;
    screen_consolidated_composites_in(&mut s, &mut state, factor_data, sphere_factor_data, o.sphere)?;
    if apply_component_rules(&mut s, &state, o, deadline)? {
        state = consolidated_state_in(&s, minimality, separations, o.involution, known_primes, topology)?;
        screen_consolidated_composites_in(&mut s, &mut state, factor_data, sphere_factor_data, o.sphere)?;
    }
    if affine_refine_consolidated(&mut s, &state, o.affine_max_size, o.involution, deadline)? {
        state = consolidated_state_in(&s, minimality, separations, o.involution, known_primes, topology)?;
        screen_consolidated_composites_in(&mut s, &mut state, factor_data, sphere_factor_data, o.sphere)?;
    }
    apply_consolidated_statuses_in(&mut s, &state, o.complete_through, o.sphere);
    save(&s)?;
    if o.rules_only {
        reports(&s, o, None, Some((&state, separations)))?;
        eprintln!(
            "Stopped: rule_pass_finished; completed_rounds={}; active_candidate_classes={}",
            s.round,
            (0..state.classes.len())
                .filter(|&i| class_needs_search(&state, i, o.complete_through))
                .count()
        );
        return Ok(());
    }
    let stop_reason = loop {
        let before = (0..state.classes.len())
            .filter(|&i| class_needs_search(&state, i, o.complete_through))
            .count();
        if before == 0 {
            break "no_active_classes";
        }
        if expired(deadline) {
            break "time_budget";
        }
        if s.round >= o.max_rounds {
            break "round_budget";
        }
        if o.deterministic && s.round > 0 {
            break "deterministic_pass_finished";
        }
        if o.stall_rounds > 0 && s.stable >= o.stall_rounds {
            break "stall_budget";
        }

        eprintln!("Consolidated round {} | active candidate-prime classes: {} | unresolved comparisons: {}",
            s.round, before, state.remaining_comparisons);
        let round_seed = o
            .seed
            .wrapping_add((s.round as u64).wrapping_mul(0x9E3779B97F4A7C15));
        let active: Vec<usize> = (0..state.classes.len())
            .filter(|&i| class_needs_search(&state, i, o.complete_through))
            .collect();
        let attempts: Vec<(usize, Result<SearchResult, String>)> = active
            .par_iter()
            .map(|&class_index| {
                let class = &state.classes[class_index];
                let row = class.leader;
                if expired(deadline) {
                    return (
                        class_index,
                        Err("consolidated_search: time_budget_exceeded; nodes=0".into()),
                    );
                }
                let gc = class.representative.clone();
                let result = if o.deterministic {
                    if o.sphere { sphere::search_deterministic(&gc, o.first, o.second, o.involution, deadline) } else { search_deterministic(&gc, o.first, o.second, o.involution, deadline) }
                } else {
                    let mut rng = Rng::new(round_seed.wrapping_add(row as u64));
                    if o.sphere { sphere::search_random(&gc, o.second, o.first, &mut rng, o.involution, deadline) } else { search_random(&gc, o.second, o.first, &mut rng, o.involution, deadline) }
                };
                (class_index, Ok(result))
            })
            .collect();

        let mut found_target = false;
        for (class_index, attempt) in attempts {
            let class = &state.classes[class_index];
            let leader = class.leader;
            match attempt {
                Err(diagnostic) => set_component_diagnostic_in(&mut s, class, diagnostic, o.sphere)?,
                Ok(result) => match result.outcome {
                    SearchOutcome::Reduced { target } => {
                        if class.minimum_crossings > 0
                            && target.signs.len() < class.minimum_crossings
                        {
                            return Err(format!(
                                "class led by row {}: search found a {}-crossing target contradicting its {}-crossing minimum certificate",
                                leader + 1, target.signs.len(), class.minimum_crossings
                            ));
                        }
                        propagate_component_target_in(&mut s, class, &target, o.involution, o.sphere)?;
                        found_target = true;
                    }
                    SearchOutcome::RandomBudgetExhausted => {
                        set_component_diagnostic_in(
                            &mut s,
                            class,
                            format!(
                                "consolidated_search: random_budget_exhausted; nodes={}",
                                result.nodes
                            ),
                            o.sphere,
                        )?;
                    }
                    SearchOutcome::BoundedGraphExhausted => {
                        set_component_diagnostic_in(
                            &mut s,
                            class,
                            format!(
                                "consolidated_search: bounded_graph_exhausted; nodes={}",
                                result.nodes
                            ),
                            o.sphere,
                        )?;
                    }
                    SearchOutcome::NodeBudgetExceeded => {
                        set_component_diagnostic_in(
                            &mut s,
                            class,
                            format!(
                                "consolidated_search: node_budget_exceeded; nodes={}",
                                result.nodes
                            ),
                            o.sphere,
                        )?;
                    }
                    SearchOutcome::TimeBudgetExceeded => {
                        set_component_diagnostic_in(
                            &mut s,
                            class,
                            format!(
                                "consolidated_search: time_budget_exceeded; nodes={}",
                                result.nodes
                            ),
                            o.sphere,
                        )?;
                    }
                },
            }
        }
        s.round += 1;
        if found_target {
            state = consolidated_state_in(&s, minimality, separations, o.involution, known_primes, topology)?;
            screen_consolidated_composites_in(&mut s, &mut state, factor_data, sphere_factor_data, o.sphere)?;
            if affine_refine_consolidated(
                &mut s,
                &state,
                o.affine_max_size,
                o.involution,
                deadline,
            )? {
                state = consolidated_state_in(&s, minimality, separations, o.involution, known_primes, topology)?;
                screen_consolidated_composites_in(&mut s, &mut state, factor_data, sphere_factor_data, o.sphere)?;
            }
            apply_consolidated_statuses_in(&mut s, &state, o.complete_through, o.sphere);
        } else {
            apply_consolidated_statuses_in(&mut s, &state, o.complete_through, o.sphere);
        }
        let after = (0..state.classes.len())
            .filter(|&i| class_needs_search(&state, i, o.complete_through))
            .count();
        s.stable = if !found_target && after == before {
            s.stable + 1
        } else {
            0
        };
        save(&s)?;
    };
    save(&s)?;
    reports(
        &s,
        o,
        if minimality.bytes.is_empty() {
            None
        } else {
            Some(minimality)
        },
        Some((&state, separations)),
    )?;
    let candidate_classes = state
        .classes
        .iter()
        .filter(|c| reported_status(&s.records[c.leader].status) == "candidate_prime")
        .count();
    let active_classes = (0..state.classes.len())
        .filter(|&i| !state.composite[i] && class_needs_search(&state, i, o.complete_through))
        .count();
    eprintln!("Stopped: {stop_reason}; completed_rounds={}; classes={}; candidate_prime_classes={}; active_candidate_prime_classes={}; remaining_comparisons={}. Saved-search component edges are computational evidence, not independently replayed move proofs.",
        s.round, state.classes.len(), candidate_classes, active_classes, state.remaining_comparisons);
    eprintln!(
        "Topology: {}\nOutput: {}\nCheckpoint: {}",
        if o.sphere { "sphere" } else { "plane" },
        o.output.display(),
        o.checkpoint.display()
    );
    Ok(())
}
fn absolute(path: &Path) -> Result<PathBuf, String> {
    if path.exists() {
        return fs::canonicalize(path).map_err(|e| e.to_string());
    }
    let parent = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let p = fs::canonicalize(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
    Ok(p.join(path.file_name().ok_or("missing file name")?))
}
fn destinations(o: &Options) -> Result<(), String> {
    let mut paths = vec![
        o.input.clone(),
        o.checkpoint.clone(),
        o.output.clone(),
        PathBuf::from(format!("{}.diagnostics.tsv", o.output.display())),
        PathBuf::from(format!("{}.affine.tsv", o.output.display())),
        PathBuf::from(format!("{}.consolidation.tsv", o.output.display())),
    ];
    if let Some(path) = &o.minimality {
        paths.push(path.clone());
        paths.push(PathBuf::from(format!(
            "{}.minimality.tsv",
            o.output.display()
        )));
    }
    if let Some(path) = &o.separations {
        paths.push(path.clone());
    }
    if let Some(path) = &o.known_primes {
        paths.push(path.clone());
    }
    if let Some(path) = &o.factor_invariants {
        paths.push(path.clone());
    }
    if let Some(path) = &o.sphere_factor_invariants { paths.push(path.clone()); }
    let mut seen = BTreeSet::new();
    for p in paths {
        if !seen.insert(absolute(&p)?) {
            return Err("input, checkpoint, output and report paths must be distinct".into());
        }
    }
    Ok(())
}
fn atomic_write(
    path: &Path,
    write: impl FnOnce(&mut std::io::BufWriter<fs::File>) -> std::io::Result<()>,
) -> Result<(), String> {
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let tmp = PathBuf::from(format!(
        "{}.tmp.{}.{stamp}",
        path.display(),
        std::process::id()
    ));
    let result = (|| {
        let file = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
        let mut out = std::io::BufWriter::new(file);
        write(&mut out)?;
        out.flush()?;
        out.get_ref().sync_all()?;
        drop(out);
        fs::rename(&tmp, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result.map_err(|e: std::io::Error| format!("{}: {e}", path.display()))
}
fn escaped(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('\t', "\\t")
        .replace('\n', "\\n")
        .replace('\r', "\\r")
}
/// Map technical search/frontier states to the four public classification labels.
/// The stored states remain unchanged for resume compatibility.
fn reported_status(status: &str) -> &'static str {
    match status {
        "prime" | "known_prime" => "prime",
        "composite" => "composite",
        "not_prime" | "reduced" | "below_frontier" | "consolidated_alias" | "mirror"
        | "reverse" | "mirror_reverse" => "not_prime",
        "unresolved" | "minimal_singleton" | "separated_representative" => "candidate_prime",
        _ => "candidate_prime",
    }
}
fn reports(
    s: &Snapshot,
    o: &Options,
    minimality: Option<&MinimalityData>,
    consolidated: Option<(&ConsolidatedState, &knotoid::separations::SeparationSet)>,
) -> Result<(), String> {
    let mut class_owner = vec![None; s.records.len()];
    if let Some((state, _)) = consolidated {
        for (class_index, class) in state.classes.iter().enumerate() {
            for &member in &class.members {
                class_owner[member] = Some(class_index);
            }
        }
    }
    atomic_write(&o.output, |out| {
        for (row, r) in s.records.iter().enumerate() {
            let shown_gc = class_owner[row]
                .and_then(|i| {
                    consolidated.map(|(state, _)| {
                        let class = &state.classes[i];
                        if row == class.leader
                            && reported_status(&r.status) != "not_prime"
                            && reported_status(&r.status) != "composite"
                        {
                            class.representative.format()
                        } else {
                            r.gc.clone()
                        }
                    })
                })
                .unwrap_or_else(|| r.gc.clone());
            writeln!(
                out,
                "{}\t{}\t{}",
                shown_gc,
                r.partition,
                reported_status(&r.status)
            )?;
        }
        Ok(())
    })?;
    atomic_write(
        Path::new(&format!("{}.diagnostics.tsv", o.output.display())),
        |out| {
            if o.sphere { writeln!(out, "#topology=sphere; endpoints_are_auxiliary_tail_region_arcs")?; }
            writeln!(out, "row\tstatus\toutcome\treduction_target")?;
            for (i, r) in s.records.iter().enumerate() {
                writeln!(
                    out,
                    "{}\t{}\t{}\t{}",
                    i + 1,
                    reported_status(&r.status),
                    escaped(&r.diagnostic),
                    escaped(&r.target)
                )?;
            }
            Ok(())
        },
    )?;
    atomic_write(
        Path::new(&format!("{}.affine.tsv", o.output.display())),
        |out| {
            writeln!(out, "row\tpartition\tbucket\tjoint_orbit_signature")?;
            let mut keys: BTreeSet<&str> = BTreeSet::new();
            for r in &s.records {
                if !r.affine.is_empty() {
                    keys.insert(&r.affine);
                }
            }
            let ids: BTreeMap<_, _> = keys
                .into_iter()
                .enumerate()
                .map(|(i, s)| (s, i + 1))
                .collect();
            for (i, r) in s.records.iter().enumerate() {
                if !r.affine.is_empty() {
                    writeln!(
                        out,
                        "{}\t{}\t{}\t{}",
                        i + 1,
                        r.partition,
                        ids[r.affine.as_str()],
                        r.affine
                    )?;
                }
            }
            Ok(())
        },
    )?;
    if let Some(data) = minimality {
        atomic_write(
            Path::new(&format!("{}.minimality.tsv", o.output.display())),
            |out| {
                writeln!(
                    out,
                    "row\tminimum_crossings\torbit_key\treference_id\tresult"
                )?;
                for (i, (r, cert)) in s.records.iter().zip(&data.rows).enumerate() {
                    let result = if cert.minimum_crossings == 6 {
                        if r.status == "minimal_singleton" {
                            "certified_minimum_6_active_orbit_singleton"
                        } else {
                            "certified_minimum_6"
                        }
                    } else {
                        "reference_match_inconclusive"
                    };
                    writeln!(
                        out,
                        "{}\t{}\t{}\t{}\t{}",
                        i + 1,
                        cert.minimum_crossings,
                        escaped(&cert.orbit_key),
                        cert.reference_id,
                        result
                    )?;
                }
                Ok(())
            },
        )?;
    }
    if let Some((state, separation_set)) = consolidated {
        atomic_write(
            Path::new(&format!("{}.consolidation.tsv", o.output.display())),
            |out| {
                if o.sphere { writeln!(out, "#topology=sphere; endpoints_are_auxiliary_tail_region_arcs")?; }
                writeln!(out, "#schema=knotoid-consolidation-v1")?;
                writeln!(out, "#meaning=operational_saved_search_equivalence; not independently replayed move proofs")?;
                writeln!(
                    out,
                    "#separation_report_sha256={}; manifest_sha256={}; source_identity_metadata={}",
                    separation_set.report_sha256,
                    separation_set.manifest_sha256,
                    separation_set.source_identity
                )?;
                let candidates = state
                    .classes
                    .iter()
                    .filter(|c| reported_status(&s.records[c.leader].status) == "candidate_prime")
                    .count();
                let active = (0..state.classes.len())
                    .filter(|&i| !state.composite[i] && class_needs_search(state, i, o.complete_through))
                    .count();
                writeln!(out, "#classes={}; source_rows={}; imported_separations={}; class_inequalities={}; candidate_prime_classes={}; active_candidate_prime_classes={}; remaining_comparisons={}", state.classes.len(), s.records.len(), separation_set.entries.len(), state.class_inequalities.len(), candidates, active, state.remaining_comparisons)?;
                writeln!(out, "class\tleader_row\tstatus\tminimum_crossings\tpolynomial_orbit_key\tmember_rows\trepresentative_anchor_row\trepresentative_kind\trepresentative_gauss_code\tcompetitors\tcached_affine")?;
                for (i, class) in state.classes.iter().enumerate() {
                    let member_rows = class
                        .members
                        .iter()
                        .map(|m| (*m + 1).to_string())
                        .collect::<Vec<_>>()
                        .join(",");
                    writeln!(
                        out,
                        "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}",
                        i + 1,
                        class.leader + 1,
                        reported_status(&s.records[class.leader].status),
                        class.minimum_crossings,
                        escaped(&class.orbit_key),
                        member_rows,
                        class.representative_row + 1,
                        class.representative_kind,
                        escaped(&class.representative.format()),
                        state.competitor_counts[i],
                        if class.affine.is_some() { "yes" } else { "no" }
                    )?;
                }
                writeln!(out, "#imported_separation_edges")?;
                writeln!(
                    out,
                    "left_row\tright_row\tleft_class_leader\tright_class_leader\tevidence_id"
                )?;
                let mut row_owner = vec![0usize; s.records.len()];
                for (class_index, class) in state.classes.iter().enumerate() {
                    for &member in &class.members {
                        row_owner[member] = class_index;
                    }
                }
                for edge in &separation_set.entries {
                    let left = edge.left_row - 1;
                    let right = edge.right_row - 1;
                    writeln!(
                        out,
                        "{}\t{}\t{}\t{}\t{}",
                        edge.left_row,
                        edge.right_row,
                        state.classes[row_owner[left]].leader + 1,
                        state.classes[row_owner[right]].leader + 1,
                        escaped(&edge.evidence_id)
                    )?;
                }
                Ok(())
            },
        )?;
    }
    if consolidated.is_some() {
        return Ok(());
    }
    let mut groups: BTreeMap<String, Vec<&Record>> = BTreeMap::new();
    for (i, r) in s
        .records
        .iter()
        .enumerate()
        .filter(|(_, r)| r.status == "unresolved")
    {
        let key = minimality
            .map(|d| d.rows[i].orbit_key.clone())
            .unwrap_or_else(|| r.partition.clone());
        groups.entry(key).or_default().push(r);
    }
    let (mut separated, mut unknown) = (0u128, 0u128);
    for rs in groups
        .values()
        .filter(|rs| rs.len() >= 2 && rs.len() <= o.affine_max_size)
    {
        for i in 0..rs.len() {
            for j in i + 1..rs.len() {
                if !rs[i].affine.is_empty()
                    && !rs[j].affine.is_empty()
                    && rs[i].affine != rs[j].affine
                {
                    separated += 1
                } else {
                    unknown += 1
                }
            }
        }
    }
    let group_label = if minimality.is_some() {
        "canonical polynomial-orbit groups"
    } else {
        "input partitions"
    };
    eprintln!("Affine comparisons within eligible {group_label}: separated={separated}, unresolved={unknown}. Equal signatures never imply equivalence.");
    Ok(())
}

pub fn run(args: &[String]) -> Result<(), String> {
    let o = options(args)?;
    if o.attach_known_primes && (!o.resume || o.known_primes.is_none()) {
        return Err("--attach-known-primes requires --resume and --known-primes FILE".into());
    }
    if o.attach_known_primes && o.migrate_v2 {
        return Err("--attach-known-primes and --migrate-v2 are separate checkpoint migrations".into());
    }
    destinations(&o)?;
    let started = Instant::now();
    let deadline = match o.max_seconds {
        Some(t) => Some(started.checked_add(t).ok_or("time budget too large")?),
        None => None,
    };
    let input = fs::read_to_string(&o.input).map_err(|e| e.to_string())?;
    let mut s = if o.resume {
        let cp = checkpoint::load(&o.checkpoint).map_err(|e| format!("checkpoint: {e}"))?;
        if cp.input != input {
            return Err("resume input differs from checkpoint".into());
        }
        cp
    } else {
        if o.checkpoint.exists() {
            return Err(
                "checkpoint already exists; use --resume or choose a new --checkpoint".into(),
            );
        }
        let rs = records(&input, &o)?;
        Snapshot {
            input,
            settings: base_settings(&o),
            round: 0,
            stable: 0,
            records: rs,
        }
    };
    let minimality = o
        .minimality
        .as_deref()
        .map(|path| minimality_data(path, &s))
        .transpose()?;
    let known_primes = o
        .known_primes
        .as_deref()
        .map(|path| known_prime_data(path, o.involution))
        .transpose()?;
    let factor_data = o.factor_invariants.as_deref().map(|path| knotoid::composite::FactorData::load(path)).transpose()?;
    let sphere_factor_data = o.sphere_factor_invariants.as_deref().map(|path| knotoid::sphere_composite::SphereFactorData::load(path)).transpose()?;
    let separation_bytes = o
        .separations
        .as_deref()
        .map(fs::read_to_string)
        .transpose()
        .map_err(|e| format!("separation sidecar: {e}"))?;
    let source_rows = s
        .records
        .iter()
        .map(|r| checked_gc(&r.gc))
        .collect::<Result<Vec<_>, _>>()?;
    let separations = if let Some(path) = o.separations.as_deref() {
        let set = knotoid::separations::load_separations(path, &source_rows)?;
        if set.symmetry_images != if o.involution { 8 } else { 4 } {
            return Err("separation evidence symmetry scope does not match --involution".into());
        }
        Some(set)
    } else {
        None
    };
    let evidence = minimality.clone().unwrap_or_else(|| MinimalityData {
        bytes: String::new(),
        rows: s
            .records
            .iter()
            .map(|r| MinimalityRow {
                minimum_crossings: 0,
                orbit_key: r.partition.clone(),
                reference_id: String::new(),
            })
            .collect(),
    });
    let empty_separations = knotoid::separations::SeparationSet {
        report_sha256: String::new(),
        manifest_sha256: String::new(),
        source_identity: String::new(),
        symmetry_images: if o.involution { 8 } else { 4 },
        entries: Vec::new(),
    };
    let validation_topology = if o.sphere { consolidation::Topology::Sphere } else { consolidation::Topology::Plane };
    let _validated_state = consolidated_state_in(
        &s,
        &evidence,
        separations.as_ref().unwrap_or(&empty_separations),
        o.involution,
        known_primes.as_ref(),
        validation_topology,
    )?;
    let expected_settings = settings(
        &o,
        minimality.as_ref(),
        separation_bytes.as_deref(),
        known_primes.as_ref(),
        factor_data.as_ref(),
        sphere_factor_data.as_ref(),
    );
    if o.resume {
        if s.settings != expected_settings {
            let known_import_matches = o.attach_known_primes
                && known_primes.is_some()
                && s.settings == settings(&o, minimality.as_ref(), separation_bytes.as_deref(), None, factor_data.as_ref(), sphere_factor_data.as_ref());
            let sphere_factor_attach_matches = o.attach_sphere_factors
                && sphere_factor_data.is_some()
                && s.settings == settings(&o, minimality.as_ref(), separation_bytes.as_deref(), known_primes.as_ref(), factor_data.as_ref(), None);
            if !known_import_matches && !sphere_factor_attach_matches {
                return Err("resume settings or pinned sidecar bytes differ; use a new checkpoint for this classifier version or factor sidecar".into());
            }
            if known_import_matches {
                preserve_checkpoint_as(&o.checkpoint, "pre_known_primes_import")?;
            }
            if sphere_factor_attach_matches { preserve_checkpoint_as(&o.checkpoint, "pre_sphere_factors_import")?; }
            s.settings = expected_settings.clone();
        }
    } else {
        s.settings = expected_settings;
    }
    run_consolidated(
        s,
        &o,
        &evidence,
        separations.as_ref().unwrap_or(&empty_separations),
        known_primes.as_ref(),
        factor_data.as_ref(),
        sphere_factor_data.as_ref(),
        deadline,
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn composite_fixture() -> &'static str {
        // Planar six-crossing Gauss diagram; the current operational block
        // screen returns true. This test does not claim nontrivial factors.
        "-1 -2 -3 3 -4 2 -5 1 5 6 -6 4\t--++++\t0 7 8"
    }

    fn noncomposite_fixture() -> &'static str {
        "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9"
    }

    fn known_data(name: &str, code: &str) -> KnownPrimeData {
        KnownPrimeData {
            bytes: format!("fixture known prime: {name}"),
            entries: vec![KnownPrimeEntry {
                name: name.into(),
                code: checked_gc(code).unwrap(),
            }],
        }
    }

    fn factor_data_fixture() -> knotoid::composite::FactorData {
        knotoid::composite::FactorData::load(
            Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/composite_factors.tsv"),
        ).unwrap()
    }

    fn certified_composite_fixture_code() -> String {
        let row = include_str!("../tests/fixtures/composite_cases.tsv").lines().nth(1).unwrap();
        let f: Vec<_> = row.split('\t').collect();
        format!("{}\t{}\t{}", f[3], f[4], f[5])
    }

    fn r1_extension(gc: &GaussCode) -> GaussCode {
        let regs = regions(&build_pd(gc));
        for split in 0..gc.crossings.len() as i32 {
            for orientation in [-1, 1] {
                for sign in [-1, 1] {
                    for over in [0, 1] {
                        let candidate = add_r1(gc, &regs, (split, orientation), sign, over);
                        if greedy_decreasing_for_test(&candidate).is_some_and(|reduced| {
                            consolidation::orbit_key(&reduced, false) == consolidation::orbit_key(gc, false)
                        }) {
                            return candidate;
                        }
                    }
                }
            }
        }
        panic!("a planar R1 extension of the certified fixture exists")
    }

    fn greedy_decreasing_for_test(gc: &GaussCode) -> Option<GaussCode> {
        knotoid::simplify::greedy_decreasing(gc).ok()
    }

    fn consolidated_fixture(
        codes: &[&str],
    ) -> (
        Snapshot,
        MinimalityData,
        knotoid::separations::SeparationSet,
    ) {
        let records = codes
            .iter()
            .map(|code| Record {
                gc: (*code).into(),
                partition: "p".into(),
                status: "unresolved".into(),
                diagnostic: "not_searched".into(),
                target: String::new(),
                affine: String::new(),
            })
            .collect::<Vec<_>>();
        let snapshot = Snapshot {
            input: String::new(),
            settings: String::new(),
            round: 0,
            stable: 0,
            records,
        };
        let data = MinimalityData {
            bytes: String::new(),
            rows: codes
                .iter()
                .map(|_| MinimalityRow {
                    minimum_crossings: 0,
                    orbit_key: "aa".repeat(32),
                    reference_id: "bb".repeat(32),
                })
                .collect(),
        };
        let separations = knotoid::separations::SeparationSet {
            report_sha256: "".into(),
            manifest_sha256: "".into(),
            source_identity: "".into(),
            symmetry_images: 8,
            entries: Vec::new(),
        };
        (snapshot, data, separations)
    }

    #[test]
    fn uncertified_positive_is_advisory_and_remains_searchable() {
        let (mut snapshot, data, separations) =
            consolidated_fixture(&[composite_fixture(), noncomposite_fixture()]);
        let mut state = consolidated_state(&snapshot, &data, &separations, true, None).unwrap();
        assert_eq!(state.competitor_counts, [1, 1]);
        assert_eq!(state.remaining_comparisons, 1);
        screen_consolidated_composites(&mut snapshot, &mut state, None).unwrap();
        assert_eq!(state.composite, [false, false]);
        assert_eq!(state.uncertain_composite, [true, false]);
        assert!(class_needs_search(&state, 0, Some(99)));
        apply_consolidated_statuses(&mut snapshot, &state, None);
        assert_eq!(reported_status(&snapshot.records[0].status), "candidate_prime");
        assert_eq!(snapshot.records[1].status, "unresolved");
        assert!(snapshot.records[0].diagnostic.contains(UNCERTAIN_COMPOSITE_MARKER));
        assert_eq!(state.remaining_comparisons, 1);

        let (mut negative, data, separations) = consolidated_fixture(&[noncomposite_fixture()]);
        let mut negative_state = consolidated_state(&negative, &data, &separations, true, None).unwrap();
        assert_eq!(negative_state.statuses, ["minimal_singleton"]);
        screen_consolidated_composites(&mut negative, &mut negative_state, None).unwrap();
        assert_eq!(negative_state.composite, [false]);
        apply_consolidated_statuses(&mut negative, &negative_state, None);
        assert_eq!(
            reported_status(&negative.records[0].status),
            "candidate_prime"
        );
    }

    #[test]
    fn empty_diagram_is_not_prime_in_plane_and_sphere_and_needs_no_search() {
        for topology in [consolidation::Topology::Plane, consolidation::Topology::Sphere] {
            let (mut snapshot, data, separations) =
                consolidated_fixture(&["empty_diagram", "empty_diagram"]);
            let mut state = consolidated_state_in(
                &snapshot,
                &data,
                &separations,
                true,
                None,
                topology,
            )
            .unwrap();

            assert_eq!(state.statuses, ["not_prime"]);
            assert_eq!(state.competitor_counts, [0]);
            assert!(!class_needs_search(&state, 0, Some(6)));
            let sphere = topology == consolidation::Topology::Sphere;
            screen_consolidated_composites_in(&mut snapshot, &mut state, None, None, sphere)
                .unwrap();
            apply_consolidated_statuses_in(&mut snapshot, &state, Some(6), sphere);
            assert!(snapshot
                .records
                .iter()
                .all(|record| reported_status(&record.status) == "not_prime"));
        }
    }

    #[test]
    fn known_prime_cannot_override_a_reduction_to_the_empty_diagram() {
        let code = "-1 1\t-\t0 1 2";
        let (mut snapshot, data, separations) = consolidated_fixture(&[code]);
        snapshot.records[0].target = "empty_diagram".into();
        let known = known_data("invalid", code);
        let result = consolidated_state(&snapshot, &data, &separations, true, Some(&known));
        assert!(matches!(result, Err(msg) if msg.contains("crossing-free diagram")));
    }

    #[test]
    fn known_prime_matches_all_eight_images_and_marks_selected_component_prime() {
        let code = noncomposite_fixture();
        let transformed = mirror(&checked_gc(code).unwrap()).format();
        let (mut snapshot, data, separations) = consolidated_fixture(&[&transformed]);
        let known = known_data("known-6", code);
        let mut state = consolidated_state(&snapshot, &data, &separations, true, Some(&known)).unwrap();
        assert_eq!(state.known_prime_names, [Some("known-6".into())]);
        assert!(!class_needs_search(&state, 0, None));
        screen_consolidated_composites(&mut snapshot, &mut state, None).unwrap();
        apply_consolidated_statuses(&mut snapshot, &state, None);
        assert_eq!(reported_status(&snapshot.records[0].status), "prime");
        assert_eq!(state.classes[0].representative, checked_gc(code).unwrap());
    }

    #[test]
    fn known_prime_propagates_from_saved_target_and_never_from_partition_equality() {
        let known_code = noncomposite_fixture();
        let unrelated = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t-+----\t6";
        let mut snapshot = consolidated_fixture(&[unrelated, known_code]).0;
        snapshot.records[0].target = known_code.into();
        let (ignored_snapshot, data, separations) =
            consolidated_fixture(&[known_code, unrelated]);
        let known = known_data("known-6", known_code);
        let mut connected = consolidated_state(&snapshot, &data, &separations, true, Some(&known)).unwrap();
        assert_eq!(connected.classes.len(), 1);
        assert_eq!(connected.known_prime_names, [Some("known-6".into())]);
        screen_consolidated_composites(&mut snapshot, &mut connected, None).unwrap();
        apply_consolidated_statuses(&mut snapshot, &connected, None);
        assert_eq!(reported_status(&snapshot.records[0].status), "prime");

        let separated = consolidated_state(&ignored_snapshot, &data, &separations, true, Some(&known)).unwrap();
        assert_eq!(separated.classes.len(), 2);
        assert_eq!(separated.known_prime_names.iter().filter(|x| x.is_some()).count(), 1);
        let known_index = separated.known_prime_names.iter().position(Option::is_some).unwrap();
        let other_index = 1 - known_index;
        assert_eq!(separated.statuses[known_index], "known_prime");
        assert_eq!(separated.statuses[other_index], "unresolved");
        assert!(class_needs_search(&separated, other_index, None));
        assert_eq!(separated.remaining_comparisons, 1);
    }

    #[test]
    fn known_prime_conflicting_with_certified_factor_witness_is_rejected() {
        let code = certified_composite_fixture_code();
        let (mut snapshot, data, separations) = consolidated_fixture(&[&code]);
        let known = known_data("contradiction", &code);
        let mut state = consolidated_state(&snapshot, &data, &separations, true, Some(&known)).unwrap();
        let error = screen_consolidated_composites(&mut snapshot, &mut state, Some(&factor_data_fixture())).unwrap_err();
        assert!(error.contains("known prime catalog entry \"contradiction\""));
        assert!(error.contains("composite screen is positive"));
    }

    #[test]
    fn known_prime_sidecar_and_checkpoint_settings_are_pinned_on_resume() {
        let code = noncomposite_fixture();
        let mut snapshot = consolidated_fixture(&[code]).0;
        snapshot.round = 57;
        snapshot.stable = 2;
        snapshot.records[0].status = "prime".into();
        snapshot.records[0].target = code.into();
        let known = known_data("known-6", code);
        snapshot.settings = format!("base\nknown-primes-sidecar-v1-bytes={}\n{}", known.bytes.len(), known.bytes);
        let path = std::env::temp_dir().join(format!("known-prime-resume-{}", std::process::id()));
        checkpoint::save(&path, &snapshot).unwrap();
        let resumed = checkpoint::load(&path).unwrap();
        assert_eq!(resumed.round, 57);
        assert_eq!(resumed.stable, 2);
        assert_eq!(resumed.records[0].status, "prime");
        assert_eq!(resumed.records[0].target, code);
        assert!(resumed.settings.contains(&known.bytes));
        let changed = format!("base\nknown-primes-sidecar-v1-bytes=1\nx");
        assert_ne!(resumed.settings, changed);
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn known_prime_sidecar_parser_requires_all_eight_images_and_prime_only_scope() {
        let text = format!(
            "#schema=knotoid-known-primes-v1\n#catalog_status=prime\n#scope=prime_rows_only\n#symmetry_images=8\n#catalog_sha256={}\n#entry_count=1\nname\tgc1\tgc2\tgc3\nfixture\t{}\n",
            "ab".repeat(32),
            noncomposite_fixture().replace('\t', "\t")
        );
        let path = std::env::temp_dir().join(format!("known-prime-sidecar-{}", std::process::id()));
        fs::write(&path, &text).unwrap();
        let parsed = known_prime_data(&path, true).unwrap();
        assert_eq!(parsed.entries.len(), 1);
        assert_eq!(parsed.bytes, text);
        let four_images = text.replace("symmetry_images=8", "symmetry_images=4");
        fs::write(&path, four_images).unwrap();
        assert!(known_prime_data(&path, true).is_err());
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn legacy_composite_marker_is_not_trusted() {
        let (mut snapshot, data, separations) = consolidated_fixture(&[composite_fixture()]);
        snapshot.records[0].diagnostic = "consolidated_composite_screen_v1=positive".into();
        let mut state = consolidated_state(&snapshot, &data, &separations, true, None).unwrap();
        screen_consolidated_composites(&mut snapshot, &mut state, None).unwrap();
        assert_eq!(state.composite, [false]);
        apply_consolidated_statuses(&mut snapshot, &state, None);
        assert_eq!(reported_status(&snapshot.records[0].status), "candidate_prime");
    }

    #[test]
    fn certified_witness_survives_status_rewrite_search_miss_and_resume() {
        let code = certified_composite_fixture_code();
        let base = checked_gc(&code).unwrap();
        let competitor = r1_extension(&base).format();
        let (mut snapshot, data, separations) = consolidated_fixture(&[&code, &competitor]);
        let factors = factor_data_fixture();
        let mut state = consolidated_state(&snapshot, &data, &separations, false, None).unwrap();
        screen_consolidated_composites(&mut snapshot, &mut state, Some(&factors)).unwrap();
        assert_eq!(state.classes.len(), 2);
        let certified_index = state.composite.iter().position(|&is_composite| is_composite).unwrap();
        assert_eq!(state.competitor_counts[certified_index], 1);
        assert!(class_needs_search(&state, certified_index, None));
        apply_consolidated_statuses(&mut snapshot, &state, None);
        let witness = state.composite_witnesses[certified_index].clone().expect("certificate retained");
        let certified_class = state.classes[certified_index].clone();
        let certified_member = certified_class.members[0];
        assert!(has_composite_screen_marker(&snapshot.records[certified_member].diagnostic));
        assert!(snapshot.records[certified_member].diagnostic.contains(&witness));

        set_component_diagnostic(&mut snapshot, &certified_class, "consolidated_search: bounded_graph_exhausted; nodes=9".into()).unwrap();
        assert!(snapshot.records[certified_member].diagnostic.contains(COMPOSITE_SCREEN_MARKER));
        assert!(snapshot.records[certified_member].diagnostic.contains(&witness));
        consolidation::target_history_from_diagnostic(&snapshot.records[certified_member].diagnostic).unwrap();

        propagate_component_target(&mut snapshot, &certified_class, &checked_gc(&competitor).unwrap(), false).unwrap();

        let mut resumed = consolidated_state(&snapshot, &data, &separations, false, None).unwrap();
        assert_eq!(resumed.classes.len(), 1);
        screen_consolidated_composites(&mut snapshot, &mut resumed, Some(&factors)).unwrap();
        apply_consolidated_statuses(&mut snapshot, &resumed, None);
        assert_eq!(resumed.composite, [true]);
        assert!(!class_needs_search(&resumed, 0, None));
        assert_eq!(resumed.composite_witnesses[0].as_deref(), Some(witness.as_str()));
        assert!(snapshot.records.iter().all(|r| has_composite_screen_marker(&r.diagnostic)));
        assert!(snapshot.records.iter().all(|r| r.diagnostic.contains(&witness)));
    }

    #[test]
    fn supplied_three_crossing_false_composite_is_not_frozen_or_promoted() {
        let code = "-1 -2 2 3 -3 1\t-+-\t0 1 2 3 4 5 6";
        let (mut snapshot, data, separations) = consolidated_fixture(&[code]);
        let mut state = consolidated_state(&snapshot, &data, &separations, false, None).unwrap();
        screen_consolidated_composites(&mut snapshot, &mut state, None).unwrap();
        assert_eq!(state.composite, [false]);
        assert!(state.uncertain_composite[0]);
        assert!(class_needs_search(&state, 0, Some(3)));
        apply_consolidated_statuses(&mut snapshot, &state, Some(3));
        assert_eq!(reported_status(&snapshot.records[0].status), "candidate_prime");
    }

    #[test]
    fn component_engine_rejects_target_below_pinned_minimum() {
        let gc = "-1 -2 -3 1 -4 -5 4 -6 3 2 6 5\t--++--\t2 9";
        let mut snapshot = Snapshot {
            input: String::new(),
            settings: String::new(),
            round: 0,
            stable: 0,
            records: vec![Record {
                gc: gc.into(),
                partition: "p".into(),
                status: "reduced".into(),
                diagnostic: "legacy_status_not_recertified".into(),
                target: "-1 1\t-\t0 1 2".into(),
                affine: String::new(),
            }],
        };
        let data = MinimalityData {
            bytes: String::new(),
            rows: vec![MinimalityRow {
                minimum_crossings: 6,
                orbit_key: "00".repeat(32),
                reference_id: "11".repeat(32),
            }],
        };
        let data = MinimalityData {
            bytes: "pinned sidecar".into(),
            ..data
        };
        let separations = knotoid::separations::SeparationSet {
            report_sha256: String::new(),
            manifest_sha256: String::new(),
            source_identity: String::new(),
            symmetry_images: 4,
            entries: Vec::new(),
        };
        let error = consolidated_state(&snapshot, &data, &separations, false, None).unwrap_err();
        assert!(error.contains("minimum-crossing certificate"));
    }
}
