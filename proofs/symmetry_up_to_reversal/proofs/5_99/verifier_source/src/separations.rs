//! Strict loader for pairwise non-equivalence evidence sidecars.
//!
//! The sidecar records computational separation evidence for each of the
//! eight permitted images. This module validates provenance metadata syntax
//! and binds both exact Gauss codes to the caller's source rows; it does not
//! claim to independently verify the obstruction calculations.

use crate::GaussCode;
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;

#[derive(Clone, Debug)]
pub struct Separation {
    pub left_row: usize,
    pub right_row: usize,
    pub left: GaussCode,
    pub right: GaussCode,
    pub evidence_id: String,
}

#[derive(Clone, Debug)]
pub struct SeparationSet {
    pub report_sha256: String,
    pub manifest_sha256: String,
    /// Opaque identity of the source classifier input. Exact row codes are
    /// also checked against `source_rows`, which is the operative binding.
    pub source_identity: String,
    pub symmetry_images: usize,
    pub entries: Vec<Separation>,
}

fn valid_sha256(value: &str) -> bool {
    value.len() == 64 && value.bytes().all(|b| b.is_ascii_hexdigit())
}

/// Load a `knotoid-separations-v1` TSV. Row numbers are 1-based and are
/// checked against exact `GaussCode::format()` values in `source_rows`.
pub fn load_separations(path: &Path, source_rows: &[GaussCode]) -> Result<SeparationSet, String> {
    let text = fs::read_to_string(path)
        .map_err(|e| format!("separation sidecar {}: {e}", path.display()))?;
    let mut metadata = std::collections::BTreeMap::new();
    let mut data_lines = Vec::new();
    let mut header_seen = false;
    for (line_index, line) in text.lines().enumerate() {
        if line.is_empty() {
            continue;
        }
        if let Some(comment) = line.strip_prefix('#') {
            if header_seen {
                return Err(format!(
                    "separation sidecar line {}: metadata after header",
                    line_index + 1
                ));
            }
            let (key, value) = comment.split_once('=').ok_or_else(|| {
                format!(
                    "separation sidecar line {}: malformed metadata",
                    line_index + 1
                )
            })?;
            if metadata.insert(key.to_owned(), value.to_owned()).is_some() {
                return Err(format!(
                    "separation sidecar line {}: duplicate metadata",
                    line_index + 1
                ));
            }
            continue;
        }
        if !header_seen {
            const HEADER: &str = "left_row\tright_row\tleft_gauss\tleft_signs\tleft_exterior\tright_gauss\tright_signs\tright_exterior\tevidence_id";
            if line != HEADER {
                return Err("separation sidecar has unsupported header".into());
            }
            header_seen = true;
        } else {
            data_lines.push((line_index + 1, line));
        }
    }
    if !header_seen {
        return Err("separation sidecar is missing its header".into());
    }
    let allowed: BTreeSet<&str> = [
        "schema",
        "symmetry_images",
        "report_sha256",
        "manifest_sha256",
        "source_identity",
    ]
    .into_iter()
    .collect();
    if metadata.keys().any(|key| !allowed.contains(key.as_str())) || metadata.len() != allowed.len()
    {
        return Err("separation sidecar has missing or unsupported metadata".into());
    }
    if metadata.get("schema").map(String::as_str) != Some("knotoid-separations-v1") {
        return Err("unsupported separation sidecar schema".into());
    }
    if metadata.get("symmetry_images").map(String::as_str) != Some("8") {
        return Err("separation sidecar must cover all eight symmetry images".into());
    }
    let report_sha256 = metadata["report_sha256"].clone();
    let manifest_sha256 = metadata["manifest_sha256"].clone();
    let source_identity = metadata["source_identity"].clone();
    if !valid_sha256(&report_sha256)
        || !valid_sha256(&manifest_sha256)
        || !valid_sha256(&source_identity)
    {
        return Err("separation sidecar contains an invalid SHA-256 identity".into());
    }

    let mut pairs = BTreeSet::new();
    let mut entries = Vec::with_capacity(data_lines.len());
    for (line_number, line) in data_lines {
        let fields: Vec<_> = line.split('\t').collect();
        if fields.len() != 9 {
            return Err(format!(
                "separation sidecar line {line_number}: expected 9 fields"
            ));
        }
        let parse_row = |field: &str, name: &str| -> Result<usize, String> {
            let row: usize = field
                .parse()
                .map_err(|_| format!("line {line_number}: invalid {name}"))?;
            if row == 0 || row > source_rows.len() {
                return Err(format!("line {line_number}: {name} is out of bounds"));
            }
            Ok(row)
        };
        let left_row = parse_row(fields[0], "left row")?;
        let right_row = parse_row(fields[1], "right row")?;
        if left_row == right_row {
            return Err(format!("separation sidecar line {line_number}: self-pair"));
        }
        let pair = (left_row.min(right_row), left_row.max(right_row));
        if !pairs.insert(pair) {
            return Err(format!(
                "separation sidecar line {line_number}: duplicate pair"
            ));
        }
        if fields[8].is_empty() || fields[8].chars().any(char::is_whitespace) {
            return Err(format!(
                "separation sidecar line {line_number}: invalid evidence id"
            ));
        }
        // Compare raw source fields before parsing untrusted input. This
        // prevents malformed Gauss codes from reaching the legacy parser's
        // unwraps and avoids accepting normalization-equivalent spellings.
        let left_raw = format!("{}\t{}\t{}", fields[2], fields[3], fields[4]);
        let right_raw = format!("{}\t{}\t{}", fields[5], fields[6], fields[7]);
        if left_raw != source_rows[left_row - 1].format() {
            return Err(format!("separation sidecar line {line_number}: left source binding mismatch at row {left_row}"));
        }
        if right_raw != source_rows[right_row - 1].format() {
            return Err(format!("separation sidecar line {line_number}: right source binding mismatch at row {right_row}"));
        }
        entries.push(Separation {
            left_row,
            right_row,
            left: source_rows[left_row - 1].clone(),
            right: source_rows[right_row - 1].clone(),
            evidence_id: fields[8].to_owned(),
        });
    }
    Ok(SeparationSet {
        report_sha256,
        manifest_sha256,
        source_identity,
        symmetry_images: 8,
        entries,
    })
}
