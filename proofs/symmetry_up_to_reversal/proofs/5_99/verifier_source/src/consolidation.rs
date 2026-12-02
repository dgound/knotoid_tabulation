//! Operational saved-search source/target components for the classifier.
//!
//! Components here are bookkeeping for permitted symmetry images and targets
//! reached by the bounded move searches. They are not independently replayed
//! move certificates and are never inferred from invariant equality.

use knotoid::{change_sign, compare_gc, mir_sym, mirror, reverse_direction, GaussCode};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Topology { Plane, Sphere }

fn canonical(gc: &GaussCode, topology: Topology) -> GaussCode {
    match topology { Topology::Plane => normalized(gc), Topology::Sphere => knotoid::sphere::canonical(gc) }
}

fn normalized(gc: &GaussCode) -> GaussCode {
    use std::collections::HashMap;
    let mut labels = HashMap::new();
    let mut signs = Vec::new();
    let crossings = gc
        .crossings
        .iter()
        .map(|&visit| {
            let old = visit.unsigned_abs() as usize;
            let next = if let Some(&value) = labels.get(&old) {
                value
            } else {
                let value = labels.len() as i32 + 1;
                labels.insert(old, value);
                signs.push(gc.signs[old - 1]);
                value
            };
            if visit < 0 {
                -next
            } else {
                next
            }
        })
        .collect();
    let mut endpoints = gc.endpoints.clone();
    endpoints.sort_unstable();
    endpoints.dedup();
    GaussCode {
        crossings,
        signs,
        endpoints,
    }
}

#[derive(Clone, Debug)]
pub struct RowEvidence {
    pub row: usize,
    pub source: GaussCode,
    pub targets: Vec<GaussCode>,
    pub affine: String,
    pub orbit_key: String,
    /// True when `orbit_key` comes from a pinned certificate sidecar.
    pub authoritative_orbit: bool,
    pub minimum_crossings: usize,
}

#[derive(Clone, Debug)]
pub struct Class {
    /// Zero-based record index of the stable source-row leader.
    pub leader: usize,
    /// Zero-based record indices, sorted by source row.
    pub members: Vec<usize>,
    pub representative: GaussCode,
    pub representative_row: usize,
    pub representative_kind: &'static str,
    pub orbit_key: String,
    pub minimum_crossings: usize,
    /// Common cached complete affine orbit signature, if one exists.
    pub affine: Option<String>,
    /// Exact saved target nodes (including historical consolidated targets),
    /// deterministically sorted and deduplicated.
    pub target_history: Vec<GaussCode>,
}

const HISTORY_MARKER: &str = "consolidated_target_history_v1=";

fn hex_encode(bytes: &[u8]) -> String {
    const DIGITS: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &byte in bytes {
        out.push(DIGITS[(byte >> 4) as usize] as char);
        out.push(DIGITS[(byte & 15) as usize] as char);
    }
    out
}

fn hex_decode(value: &str) -> Result<Vec<u8>, String> {
    if value.len() % 2 != 0 {
        return Err("odd-length target-history hex".into());
    }
    let digit = |b: u8| -> Option<u8> {
        match b {
            b'0'..=b'9' => Some(b - b'0'),
            b'a'..=b'f' => Some(b - b'a' + 10),
            b'A'..=b'F' => Some(b - b'A' + 10),
            _ => None,
        }
    };
    value
        .as_bytes()
        .chunks_exact(2)
        .map(|pair| {
            let hi = digit(pair[0]).ok_or("invalid target-history hex")?;
            let lo = digit(pair[1]).ok_or("invalid target-history hex")?;
            Ok((hi << 4) | lo)
        })
        .collect()
}

/// Strictly decode versioned target-node history stored in the V2 diagnostic.
pub fn target_history_from_diagnostic(diagnostic: &str) -> Result<Vec<GaussCode>, String> {
    if diagnostic.matches("consolidated_target_history_").count() > 1 {
        return Err("duplicate or unsupported consolidated target-history marker".into());
    }
    if diagnostic.contains("consolidated_target_history_") && !diagnostic.contains(HISTORY_MARKER) {
        return Err("unsupported consolidated target-history version".into());
    }
    let Some((_, payload)) = diagnostic.split_once(HISTORY_MARKER) else {
        return Ok(Vec::new());
    };
    if payload.contains(';') {
        return Err("unexpected text after consolidated target-history marker".into());
    }
    if payload.is_empty() {
        return Err("empty consolidated target-history marker".into());
    }
    let mut previous: Option<String> = None;
    payload
        .split(',')
        .map(|item| {
            let bytes = hex_decode(item)?;
            let text = String::from_utf8(bytes).map_err(|_| "target-history is not UTF-8")?;
            if previous.as_ref().is_some_and(|prior| prior >= &text) {
                return Err("target-history entries are not strictly sorted and unique".into());
            }
            previous = Some(text.clone());
            if text == "empty_diagram" {
                return Ok(GaussCode {
                    crossings: Vec::new(),
                    signs: Vec::new(),
                    endpoints: vec![0],
                });
            }
            let fields: Vec<_> = text.split('\t').collect();
            if fields.len() != 3 {
                return Err("target-history has malformed Gauss fields".into());
            }
            let crossings = fields[0]
                .split_whitespace()
                .map(|x| {
                    x.parse::<i32>()
                        .map_err(|_| "target-history has an invalid crossing visit".to_owned())
                })
                .collect::<Result<Vec<_>, _>>()?;
            let signs = fields[1]
                .chars()
                .map(|c| match c {
                    '+' => Ok(1),
                    '-' => Ok(-1),
                    _ => Err("target-history has an invalid crossing sign".to_owned()),
                })
                .collect::<Result<Vec<_>, _>>()?;
            let endpoints = fields[2]
                .split_whitespace()
                .map(|x| {
                    x.parse::<i32>()
                        .map_err(|_| "target-history has an invalid exterior arc".to_owned())
                })
                .collect::<Result<Vec<_>, _>>()?;
            let n = signs.len();
            if crossings.len() != 2 * n {
                return Err("target-history crossing count is inconsistent".into());
            }
            let mut seen = vec![[false; 2]; n + 1];
            for &visit in &crossings {
                let label = visit.unsigned_abs() as usize;
                if label == 0 || label > n || seen[label][usize::from(visit > 0)] {
                    return Err("target-history crossing labels are invalid".into());
                }
                seen[label][usize::from(visit > 0)] = true;
            }
            if seen.iter().skip(1).any(|visits| !visits[0] || !visits[1]) {
                return Err("target-history crossing labels are incomplete".into());
            }
            if endpoints.is_empty() || endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n) {
                return Err("target-history exterior arcs are invalid".into());
            }
            let gc = GaussCode {
                crossings,
                signs,
                endpoints,
            };
            if gc.format() != text {
                return Err("target-history Gauss code is not canonical".into());
            }
            Ok(gc)
        })
        .collect()
}

pub fn diagnostic_without_history(diagnostic: &str) -> &str {
    diagnostic
        .split_once(HISTORY_MARKER)
        .map(|(prefix, _)| prefix.trim_end_matches([' ', ';']))
        .unwrap_or(diagnostic)
}

/// Attach sorted/deduplicated history using an ASCII-only diagnostic marker.
pub fn attach_target_history(diagnostic: &str, history: &[GaussCode]) -> String {
    let base = diagnostic_without_history(diagnostic);
    let mut names = history.iter().map(GaussCode::format).collect::<Vec<_>>();
    names.sort();
    names.dedup();
    if names.is_empty() {
        return base.to_owned();
    }
    let encoded = names
        .iter()
        .map(|name| hex_encode(name.as_bytes()))
        .collect::<Vec<_>>()
        .join(",");
    if base.is_empty() {
        format!("{HISTORY_MARKER}{encoded}")
    } else {
        format!("{base}; {HISTORY_MARKER}{encoded}")
    }
}

pub fn symmetry_images(gc: &GaussCode, involution: bool) -> Vec<(&'static str, GaussCode)> {
    let gc = normalized(gc);
    let mirror_gc = mirror(&gc);
    let reverse_gc = reverse_direction(&gc);
    let reverse_mirror = reverse_direction(&mirror_gc);
    let mut images = vec![
        ("identity", normalized(&gc)),
        ("mirror", normalized(&mirror_gc)),
        ("reverse", normalized(&reverse_gc)),
        ("reverse_mirror", normalized(&reverse_mirror)),
    ];
    if involution {
        let sign = change_sign(&gc);
        let mirsym = mir_sym(&gc);
        images.extend([
            ("change_sign", normalized(&sign)),
            ("reverse_change_sign", normalized(&reverse_direction(&sign))),
            ("mir_sym", normalized(&mirsym)),
            ("reverse_mir_sym", normalized(&reverse_direction(&mirsym))),
        ]);
    }
    images
}

pub fn symmetry_images_in(gc: &GaussCode, involution: bool, topology: Topology) -> Vec<(&'static str, GaussCode)> {
    if topology == Topology::Plane { return symmetry_images(gc, involution); }
    let base = canonical(gc, topology);
    let mirror_gc = mirror(&base);
    let reverse_gc = reverse_direction(&base);
    let reverse_mirror = reverse_direction(&mirror_gc);
    let mut images = vec![
        ("identity", canonical(&base, topology)),
        ("mirror", canonical(&mirror_gc, topology)),
        ("reverse", canonical(&reverse_gc, topology)),
        ("reverse_mirror", canonical(&reverse_mirror, topology)),
    ];
    if involution {
        let sign = change_sign(&base);
        let mirsym = mir_sym(&base);
        images.extend([
            ("change_sign", canonical(&sign, topology)),
            ("reverse_change_sign", canonical(&reverse_direction(&sign), topology)),
            ("mir_sym", canonical(&mirsym, topology)),
            ("reverse_mir_sym", canonical(&reverse_direction(&mirsym), topology)),
        ]);
    }
    images
}

/// Canonical key for only the explicitly permitted symmetry images.
pub fn orbit_key(gc: &GaussCode, involution: bool) -> String {
    symmetry_images(gc, involution)
        .into_iter()
        .map(|(_, g)| g)
        .min_by(|a, b| match compare_gc(a, b) {
            1 => std::cmp::Ordering::Less,
            -1 => std::cmp::Ordering::Greater,
            _ => a.format().cmp(&b.format()),
        })
        .expect("identity image exists")
        .format()
}

pub fn orbit_key_in(gc: &GaussCode, involution: bool, topology: Topology) -> String {
    if topology == Topology::Sphere {
        return spherical_symmetry_images(gc, involution)
            .into_iter()
            .map(|(_, image)| spherical_key(&image))
            .min()
            .expect("identity image exists");
    }
    symmetry_images_in(gc, involution, topology).into_iter().map(|(_,g)|g)
        .min_by(|a,b| match compare_gc(a,b) { 1=>std::cmp::Ordering::Less, -1=>std::cmp::Ordering::Greater, _=>a.format().cmp(&b.format()) })
        .expect("identity image exists").format()
}

/// Raw sphere symmetries need normalized labels but no chosen face. The face
/// is auxiliary on the sphere, so constructing regions here is unnecessary.
fn spherical_symmetry_images(
    gc: &GaussCode,
    involution: bool,
) -> Vec<(&'static str, GaussCode)> {
    let gc = normalized(gc);
    let mirror_gc = mirror(&gc);
    let reverse_gc = reverse_direction(&gc);
    let reverse_mirror = reverse_direction(&mirror_gc);
    let mut images = vec![
        ("identity", normalized(&gc)),
        ("mirror", normalized(&mirror_gc)),
        ("reverse", normalized(&reverse_gc)),
        ("reverse_mirror", normalized(&reverse_mirror)),
    ];
    if involution {
        let sign = change_sign(&gc);
        let mirsym = mir_sym(&gc);
        images.extend([
            ("change_sign", normalized(&sign)),
            ("reverse_change_sign", normalized(&reverse_direction(&sign))),
            ("mir_sym", normalized(&mirsym)),
            ("reverse_mir_sym", normalized(&reverse_direction(&mirsym))),
        ]);
    }
    images
}

fn spherical_key(gc: &GaussCode) -> String {
    let visits = gc
        .crossings
        .iter()
        .map(i32::to_string)
        .collect::<Vec<_>>()
        .join(" ");
    let signs = gc
        .signs
        .iter()
        .map(|&s| if s == 1 { '+' } else { '-' })
        .collect::<String>();
    format!("{visits}\t{signs}")
}

fn compare_spherical(a: &GaussCode, b: &GaussCode) -> std::cmp::Ordering {
    match knotoid::sphere::compare(a, b) {
        1 => std::cmp::Ordering::Less,
        -1 => std::cmp::Ordering::Greater,
        _ => std::cmp::Ordering::Equal,
    }
}

#[derive(Clone, Debug)]
struct UnionFind {
    parent: Vec<usize>,
    size: Vec<usize>,
}

impl UnionFind {
    fn new(n: usize) -> Self {
        Self {
            parent: (0..n).collect(),
            size: vec![1; n],
        }
    }
    fn root(&mut self, x: usize) -> usize {
        if self.parent[x] != x {
            self.parent[x] = self.root(self.parent[x]);
        }
        self.parent[x]
    }
    fn join(&mut self, a: usize, b: usize) {
        let (mut a, mut b) = (self.root(a), self.root(b));
        if a == b {
            return;
        }
        if self.size[a] < self.size[b] {
            std::mem::swap(&mut a, &mut b);
        }
        self.parent[b] = a;
        self.size[a] += self.size[b];
    }
}

fn best_image(gc: &GaussCode, involution: bool) -> (GaussCode, &'static str) {
    let (name, image) = symmetry_images(gc, involution)
        .into_iter()
        .min_by(|(na, a), (nb, b)| match compare_gc(a, b) {
            1 => std::cmp::Ordering::Less,
            -1 => std::cmp::Ordering::Greater,
            _ => a.format().cmp(&b.format()).then_with(|| na.cmp(nb)),
        })
        .expect("identity image exists");
    (image, name)
}

fn best_image_in(gc: &GaussCode, involution: bool, topology: Topology) -> (GaussCode, &'static str) {
    if topology == Topology::Plane { return best_image(gc, involution); }
    let (name, image) = spherical_symmetry_images(gc, involution)
        .into_iter()
        .min_by(|(na, a), (nb, b)| compare_spherical(a, b).then_with(|| na.cmp(nb)))
        .expect("identity image exists");
    (knotoid::sphere::canonical(&image), name)
}

/// Join rows only when their source or saved target has the same permitted
/// symmetry orbit. No invariant value is used as a union key.
pub fn build_classes(rows: &[RowEvidence], involution: bool) -> Result<Vec<Class>, String> {
    build_classes_in(rows, involution, Topology::Plane)
}

pub fn build_classes_in(rows: &[RowEvidence], involution: bool, topology: Topology) -> Result<Vec<Class>, String> {
    let mut uf = UnionFind::new(rows.len());
    let mut first_row_by_diagram: BTreeMap<String, usize> = BTreeMap::new();
    for (i, row) in rows.iter().enumerate() {
        if row.minimum_crossings > row.source.signs.len() {
            return Err(format!(
                "row {} has a minimum-crossing certificate above its source crossing count",
                row.row
            ));
        }
        let source_key = orbit_key_in(&row.source, involution, topology);
        if let Some(&other) = first_row_by_diagram.get(&source_key) {
            uf.join(i, other);
        } else {
            first_row_by_diagram.insert(source_key, i);
        }
        for target in &row.targets {
            let target_key = orbit_key_in(target, involution, topology);
            if let Some(&other) = first_row_by_diagram.get(&target_key) {
                uf.join(i, other);
            } else {
                first_row_by_diagram.insert(target_key, i);
            }
        }
    }

    let mut components: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    for i in 0..rows.len() {
        let root = uf.root(i);
        components.entry(root).or_default().push(i);
    }
    let mut result = Vec::with_capacity(components.len());
    for mut members in components.into_values() {
        members.sort_by_key(|&i| rows[i].row);
        let leader = members[0];
        let orbit = &rows[leader].orbit_key;
        let minimum = members
            .iter()
            .map(|&i| rows[i].minimum_crossings)
            .find(|&m| m > 0)
            .unwrap_or(0);
        let mut affine: Option<&str> = None;
        let mut candidates: Vec<GaussCode> = Vec::new();
        let mut target_history: BTreeMap<String, GaussCode> = BTreeMap::new();
        for &i in &members {
            let row = &rows[i];
            if row.minimum_crossings > 0 && minimum > 0 && row.minimum_crossings != minimum {
                return Err(format!(
                    "consolidated component contains inconsistent crossing-minimum certificates at source rows {} and {}",
                    rows[leader].row, row.row
                ));
            }
            if row.authoritative_orbit
                && rows[leader].authoritative_orbit
                && row.orbit_key != *orbit
            {
                return Err(format!(
                    "pinned minimality orbit keys conflict inside source/target component at rows {} and {}",
                    rows[leader].row, row.row
                ));
            }
            if row.orbit_key == *orbit {
                if let Some(sig) = (!row.affine.is_empty()).then_some(row.affine.as_str()) {
                    if affine.is_some_and(|prev| prev != sig) {
                        return Err(format!(
                        "consolidated component contains inconsistent cached affine signatures at source rows {} and {}",
                        rows[leader].row, row.row
                    ));
                    }
                    affine = Some(sig);
                }
            }
            candidates.push(row.source.clone());
            for target in &row.targets {
                target_history
                    .entry(target.format())
                    .or_insert_with(|| target.clone());
            }
            candidates.extend(row.targets.iter().cloned());
        }
        let mut best: Option<GaussCode> = None;
        for candidate in candidates {
            let (image, _) = best_image_in(&candidate, involution, topology);
            let replace = best
                .as_ref()
                .map(|prior| {
                    compare_gc(&image, prior) == 1
                        || (compare_gc(&image, prior) == 0 && image.format() < prior.format())
                })
                .unwrap_or(true);
            if replace {
                best = Some(image);
            }
        }
        let representative = best.expect("source row exists");
        let representative_orbit = orbit_key_in(&representative, involution, topology);
        let source_anchor = members
            .iter()
            .copied()
            .find(|&i| orbit_key_in(&rows[i].source, involution, topology) == representative_orbit);
        let (representative_row, representative_kind) = match source_anchor {
            Some(i) if i == leader => (leader, "source"),
            Some(i) => (i, "component_source"),
            None => (leader, "component_target"),
        };
        if minimum > 0 && representative.signs.len() < minimum {
            return Err(format!(
                "minimum-crossing certificate for source row {} exceeds its representative crossing count",
                rows[leader].row
            ));
        }
        result.push(Class {
            leader,
            members,
            representative,
            representative_row,
            representative_kind,
            orbit_key: orbit.clone(),
            minimum_crossings: minimum,
            affine: affine.map(str::to_owned),
            target_history: target_history.into_values().collect(),
        });
    }
    result.sort_by_key(|c| rows[c.leader].row);
    Ok(result)
}

/// Convert source-row inequalities into class inequalities and fail closed if
/// an imported exclusion contradicts a saved-search component.
pub fn class_separations(
    classes: &[Class],
    row_count: usize,
    row_edges: &[(usize, usize)],
) -> Result<BTreeSet<(usize, usize)>, String> {
    let mut owner = vec![usize::MAX; row_count];
    for (class_index, class) in classes.iter().enumerate() {
        for &member in &class.members {
            if member >= row_count || owner[member] != usize::MAX {
                return Err("consolidation component membership is not a partition".into());
            }
            owner[member] = class_index;
        }
    }
    if owner.iter().any(|&x| x == usize::MAX) {
        return Err("consolidation omitted an input row".into());
    }
    let mut result = BTreeSet::new();
    for &(left, right) in row_edges {
        if left >= row_count || right >= row_count || left == right {
            return Err("separation edge has invalid source-row indices".into());
        }
        let (a, b) = (owner[left], owner[right]);
        if a == b {
            return Err(format!(
                "imported separation between source rows {} and {} contradicts their consolidated component",
                left + 1, right + 1
            ));
        }
        result.insert((a.min(b), a.max(b)));
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn gc(s: &str) -> GaussCode {
        GaussCode::parse(s)
    }
    fn row(i: usize, source: &str, target: Option<&str>) -> RowEvidence {
        RowEvidence {
            row: i,
            source: gc(source),
            targets: target.map(gc).into_iter().collect(),
            affine: String::new(),
            orbit_key: "aa".repeat(32),
            authoritative_orbit: true,
            minimum_crossings: 6,
        }
    }

    #[test]
    fn targets_join_components_but_invariants_do_not() {
        let a = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t2 6";
        let b = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t+-+-++\t2 6";
        let rs = vec![row(1, a, None), row(2, b, None)];
        let classes = build_classes(&rs, false).unwrap();
        assert_eq!(classes.len(), 2);
    }

    #[test]
    fn first_appearance_relabeling_and_endpoint_order_normalize() {
        let a = gc("-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t+-----\t0 6");
        let b = gc("-2 1 3 4 5 6 -6 -5 -4 -3 -1 2\t-+----\t6 0");
        let wrong_sign_transport = gc("-2 1 3 4 5 6 -6 -5 -4 -3 -1 2\t+- ----\t6 0");
        assert_eq!(orbit_key(&a, true), orbit_key(&b, true));
        assert_ne!(orbit_key(&a, true), orbit_key(&wrong_sign_transport, true));
    }

    #[test]
    fn spherical_orbit_keys_ignore_auxiliary_faces_and_match_full_symmetry_orbit() {
        let a = gc("-1 2 1 -2\t--\t0");
        let b = gc("-1 2 1 -2\t--\t1 2 3");
        for involution in [false, true] {
            let expected = symmetry_images_in(&a, involution, Topology::Sphere)
                .into_iter()
                .map(|(_, image)| spherical_key(&image))
                .min()
                .unwrap();
            assert_eq!(orbit_key_in(&a, involution, Topology::Sphere), expected);
            assert_eq!(
                orbit_key_in(&a, involution, Topology::Sphere),
                orbit_key_in(&b, involution, Topology::Sphere)
            );
        }
    }

    #[test]
    fn target_connection_is_transitive_and_separation_conflict_fails() {
        let a = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6";
        let b = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t0";
        let rs = vec![row(1, a, Some(b)), row(2, b, None)];
        let classes = build_classes(&rs, false).unwrap();
        assert_eq!(classes.len(), 1);
        assert!(class_separations(&classes, 2, &[(0, 1)]).is_err());
    }

    #[test]
    fn historical_target_nodes_preserve_cross_round_chains() {
        let a = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t2 6";
        let x = "1 2 3 -4 -1 -2 -5 -3 -6 6 4 5\t+-++--\t1 4 6 11";
        let b = "1 2 3 -3 -2 -1 -4 -5 -6 6 4 5\t-+-+-+\t0 1 2 3 4 5 6 8 10 11";
        let y = "1 2 3 -4 -1 -2 -5 -3 -6 6 4 5\t-+--+-\t1 4 6 11";
        let without = vec![row(1, a, Some(x)), row(2, b, Some(y))];
        let before = build_classes(&without, true).unwrap().len();
        let mut with = without.clone();
        with[1].targets.push(gc(x));
        assert_eq!(before, 2);
        assert_eq!(build_classes(&with, true).unwrap().len(), 1);
    }

    #[test]
    fn representative_provenance_is_stable_after_history_copy() {
        let a = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t2 6";
        let x = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t+-+-++\t2 6";
        let mut rows = vec![row(1, a, Some(x)), row(2, x, None)];
        let first = build_classes(&rows, true).unwrap().remove(0);
        for member in 0..rows.len() {
            rows[member].targets.push(first.representative.clone());
        }
        let second = build_classes(&rows, true).unwrap().remove(0);
        assert_eq!(first.representative, second.representative);
        assert_eq!(first.representative_row, second.representative_row);
        assert_eq!(first.representative_kind, second.representative_kind);
    }

    #[test]
    fn smaller_saved_target_remains_component_representative_beside_unresolved_competitor() {
        // Synthetic bookkeeping fixture: the shorter endpoint list makes the
        // target compare smaller, without asserting a move path or diagram
        // validity for this constructed source/target pair.
        let source = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t2 6";
        let target = "1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t6";
        let competitor = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6";
        let rows = vec![row(1, source, Some(target)), row(2, competitor, None)];
        let classes = build_classes(&rows, true).unwrap();

        // The shared invariant partition does not merge the competitor. The
        // saved target is nevertheless considered when choosing class 1's
        // best permitted-symmetry representative.
        assert_eq!(classes.len(), 2);
        let first = &classes[0];
        let best_single = |candidate: &str| best_image(&gc(candidate), true).0;
        let source_best = best_single(source);
        let target_best = best_single(target);
        assert_eq!(compare_gc(&target_best, &source_best), 1);
        assert_eq!(first.representative, target_best);
        assert!(first
            .target_history
            .iter()
            .any(|saved| saved.format() == gc(target).format()));

        // Rebuilding from persisted history keeps the same representative;
        // the unresolved competitor remains a distinct comparison candidate.
        let mut resumed = rows.clone();
        resumed[0]
            .targets
            .extend(first.target_history.iter().cloned());
        let after_resume = build_classes(&resumed, true).unwrap();
        assert_eq!(after_resume.len(), 2);
        assert_eq!(after_resume[0].representative, first.representative);
    }

    #[test]
    fn target_history_encoding_is_deterministic_and_strict() {
        let a = gc("-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6");
        let b = gc("1 2 3 -4 -5 -3 -2 -1 -6 6 5 4\t-+-+-+\t2 6");
        let one = attach_target_history("status=unresolved", &[b.clone(), a.clone(), b.clone()]);
        let two = attach_target_history("status=unresolved", &[a.clone(), b.clone()]);
        assert_eq!(one, two);
        assert_eq!(target_history_from_diagnostic(&one).unwrap(), vec![a, b]);
        assert!(target_history_from_diagnostic(
            "x; consolidated_target_history_v1=78785c745c2b5c7430"
        )
        .is_err());
        assert!(target_history_from_diagnostic("x; consolidated_target_history_v2=00").is_err());
        assert!(
            target_history_from_diagnostic("x; consolidated_target_history_v1=00; junk").is_err()
        );
    }

    #[test]
    fn class_metadata_must_agree() {
        let a = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t6";
        let b = "-1 2 3 4 5 6 -6 -5 -4 -3 -2 1\t------\t0";
        let mut rs = vec![row(1, a, Some(b)), row(2, b, None)];
        rs[1].minimum_crossings = 0;
        assert!(
            build_classes(&rs, false).is_ok(),
            "an inconclusive lower-reference row is not a conflicting minimum certificate"
        );
        rs[1].orbit_key = "bb".repeat(32);
        assert!(build_classes(&rs, false)
            .unwrap_err()
            .contains("pinned minimality orbit keys conflict"));
        rs[1].orbit_key = "aa".repeat(32);
        rs[1].minimum_crossings = 6;
        rs[1].affine = "different".into();
        rs[0].affine = "signature".into();
        assert!(build_classes(&rs, false)
            .unwrap_err()
            .contains("inconsistent cached affine"));
    }
}
