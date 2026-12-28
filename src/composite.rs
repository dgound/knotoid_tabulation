//! Bounded, certificate-based planar composite detection.
//!
//! A positive result requires an explicit planar factor split and exact
//! nontriviality records for both induced factors. Missing or malformed data
//! never count as a positive result.

use crate::{build_pd, regions, GaussCode, Region};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs::{self, File};
use std::io::Read;
use std::path::Path;

const MAX_DATA_BYTES: u64 = 256 * 1024 * 1024;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CompositeWitness {
    pub kind: &'static str,
    pub cut_start: usize,
    pub cut_end: usize,
    pub factor_a: GaussCode,
    pub factor_b: GaussCode,
}

#[derive(Clone, Debug)]
pub struct FactorData {
    pub bytes: String,
    index: HashMap<(Vec<i32>, Vec<i32>, Vec<i32>), bool>,
    pub max_crossings: usize,
}

impl FactorData {
    pub fn load(path: impl AsRef<Path>) -> Result<Self, String> {
        let path = path.as_ref();
        let size = fs::metadata(path)
            .map_err(|e| format!("cannot stat factor data: {e}"))?
            .len();
        if size > MAX_DATA_BYTES {
            return Err("factor data exceeds 256 MiB limit".into());
        }
        let mut file = File::open(path).map_err(|e| format!("cannot open factor data: {e}"))?;
        let mut bytes = Vec::with_capacity(size as usize);
        file.take(MAX_DATA_BYTES + 1)
            .read_to_end(&mut bytes)
            .map_err(|e| format!("cannot read factor data: {e}"))?;
        if bytes.len() as u64 > MAX_DATA_BYTES {
            return Err("factor data exceeds 256 MiB limit".into());
        }
        let text = String::from_utf8(bytes).map_err(|_| "factor data is not UTF-8".to_string())?;
        Self::parse(text)
    }

    pub fn parse(bytes: String) -> Result<Self, String> {
        if bytes.len() as u64 > MAX_DATA_BYTES {
            return Err("factor data exceeds 256 MiB limit".into());
        }
        let mut lines = bytes.lines();
        if lines.next() != Some("#schema=knotoid-factor-invariants-v1") {
            return Err("unsupported factor data schema".into());
        }
        let hash = lines.next().ok_or("missing source hash")?;
        let h = hash
            .strip_prefix("#source_sha256=")
            .ok_or("missing source hash")?;
        if h.len() != 64 || !h.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("invalid source hash".into());
        }
        let bound = lines
            .next()
            .ok_or("missing crossing bound")?
            .strip_prefix("#max_crossings=")
            .ok_or("invalid crossing bound")?;
        let max_crossings: usize = bound.parse().map_err(|_| "invalid crossing bound")?;
        if lines.next()
            != Some("gauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key")
        {
            return Err("invalid factor data header".into());
        }
        let mut index = HashMap::new();
        for (n, line) in lines.enumerate() {
            if line.is_empty() {
                continue;
            }
            let f: Vec<_> = line.split('\t').collect();
            if f.len() != 5 {
                return Err(format!("invalid factor record {}", n + 5));
            }
            let raw = format!("{}\t{}\t{}", f[0], f[1], f[2]);
            let code = normalize(parse_code(&raw)?);
            if code.crossings.len() / 2 > max_crossings {
                return Err("factor exceeds declared crossing bound".into());
            }
            let loop_nontrivial = validate_poly_key(f[3])? != PolyKey::TrivialLoop;
            let dbc_nontrivial = validate_poly_key(f[4])? != PolyKey::TrivialDbc;
            let nontrivial = loop_nontrivial || dbc_nontrivial;
            let k = code_key(&code);
            if index.insert(k, nontrivial).is_some() {
                return Err("duplicate factor code".into());
            }
        }
        Ok(Self {
            bytes,
            index,
            max_crossings,
        })
    }

    fn certifies(&self, gc: &GaussCode) -> bool {
        self.index
            .get(&code_key(&normalize(gc.clone())))
            .copied()
            .unwrap_or(false)
    }
}

#[derive(Debug, PartialEq, Eq)]
enum PolyKey {
    TrivialLoop,
    TrivialDbc,
    Other,
}

fn validate_poly_key(s: &str) -> Result<PolyKey, String> {
    if s == "0" {
        return Ok(PolyKey::Other);
    }
    let mut prev: Option<Vec<(&str, i32)>> = None;
    for term in s.split(';') {
        let (mono, coeff) = term.split_once('=').ok_or("malformed polynomial key")?;
        let mut vars = Vec::new();
        if mono != "1" {
            for v in mono.split(',') {
                let (name, exp) = v.split_once('^').ok_or("malformed polynomial monomial")?;
                if name.is_empty()
                    || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                    || (!name.as_bytes()[0].is_ascii_alphabetic() && name.as_bytes()[0] != b'_')
                {
                    return Err("invalid polynomial variable".into());
                }
                let e: i32 = exp.parse().map_err(|_| "invalid polynomial exponent")?;
                if e == 0 || e.to_string() != exp {
                    return Err("noncanonical polynomial exponent".into());
                }
                vars.push((name, e));
            }
            if vars.windows(2).any(|w| w[0].0 >= w[1].0) {
                return Err("unsorted polynomial variables".into());
            }
            let canon = vars
                .iter()
                .map(|(n, e)| format!("{n}^{e}"))
                .collect::<Vec<_>>()
                .join(",");
            if canon != mono {
                return Err("noncanonical polynomial monomial".into());
            }
        }
        if prev.as_ref().is_some_and(|p| p >= &vars) {
            return Err("unsorted polynomial terms".into());
        }
        prev = Some(vars.clone());
        let (num, den) = coeff
            .split_once('/')
            .ok_or("malformed polynomial coefficient")?;
        let n: i128 = num.parse().map_err(|_| "invalid polynomial coefficient")?;
        let d: i128 = den.parse().map_err(|_| "invalid polynomial denominator")?;
        if d <= 0
            || n == 0
            || gcd(n.unsigned_abs(), d as u128) != 1
            || n.to_string() != num
            || d.to_string() != den
        {
            return Err("noncanonical polynomial coefficient".into());
        }
    }
    Ok(if s == "1=1/1" {
        PolyKey::TrivialLoop
    } else if s == "v^1=1/1" {
        PolyKey::TrivialDbc
    } else {
        PolyKey::Other
    })
}
fn gcd(mut a: u128, mut b: u128) -> u128 {
    while b != 0 {
        let r = a % b;
        a = b;
        b = r;
    }
    a
}

fn parse_code(s: &str) -> Result<GaussCode, String> {
    let mut p = s.split('\t');
    let c = p.next().ok_or("missing crossings")?;
    let sg = p.next().ok_or("missing signs")?;
    let e = p.next().ok_or("missing exterior")?;
    if p.next().is_some() {
        return Err("too many code fields".into());
    }
    let crossings = if c.trim().is_empty() {
        vec![]
    } else {
        c.split_whitespace()
            .map(|x| x.parse::<i32>().map_err(|_| "invalid crossing".to_string()))
            .collect::<Result<Vec<_>, _>>()?
    };
    let signs = sg
        .chars()
        .map(|x| match x {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err("invalid sign".to_string()),
        })
        .collect::<Result<Vec<_>, _>>()?;
    let endpoints = if e.trim().is_empty() {
        vec![]
    } else {
        e.split_whitespace()
            .map(|x| {
                x.parse::<i32>()
                    .map_err(|_| "invalid exterior arc".to_string())
            })
            .collect::<Result<Vec<_>, _>>()?
    };
    let gc = GaussCode {
        crossings,
        signs,
        endpoints,
    };
    validate(&gc)?;
    Ok(normalize(gc))
}
fn validate(gc: &GaussCode) -> Result<(), String> {
    if gc.crossings.len() % 2 != 0 || gc.signs.len() * 2 != gc.crossings.len() {
        return Err("invalid Gauss code lengths".into());
    }
    let n = gc.signs.len();
    let mut counts = vec![[0usize; 2]; n + 1];
    for &x in &gc.crossings {
        let a = x.unsigned_abs() as usize;
        if a == 0 || a > n {
            return Err("invalid crossing label".into());
        }
        counts[a][if x > 0 { 0 } else { 1 }] += 1;
    }
    if counts.iter().skip(1).any(|&x| x != [1, 1]) || gc.signs.iter().any(|&x| x != 1 && x != -1) {
        return Err("invalid Gauss code".into());
    }
    if gc
        .endpoints
        .iter()
        .any(|&x| x < 0 || x as usize > gc.crossings.len())
    {
        return Err("invalid exterior arc".into());
    }
    Ok(())
}
fn normalize(mut g: GaussCode) -> GaussCode {
    let mut m = BTreeMap::new();
    let mut s = Vec::new();
    for x in &mut g.crossings {
        let old = x.unsigned_abs() as usize;
        let next = if let Some(&v) = m.get(&old) {
            v
        } else {
            let v = m.len() + 1;
            m.insert(old, v);
            s.push(g.signs[old - 1]);
            v
        };
        *x = next as i32 * x.signum();
    }
    g.signs = s;
    g.endpoints.sort_unstable();
    g.endpoints.dedup();
    g
}
fn code_key(g: &GaussCode) -> (Vec<i32>, Vec<i32>, Vec<i32>) {
    (g.crossings.clone(), g.signs.clone(), g.endpoints.clone())
}

#[derive(Clone)]
struct Dsu(Vec<usize>);
impl Dsu {
    fn new(n: usize) -> Self {
        Self((0..n).collect())
    }
    fn root(&mut self, x: usize) -> usize {
        if self.0[x] != x {
            self.0[x] = self.root(self.0[x]);
        }
        self.0[x]
    }
    fn union(&mut self, a: usize, b: usize) {
        let x = self.root(a);
        let y = self.root(b);
        self.0[x] = y;
    }
}
fn face_data(gc: &GaussCode) -> Result<(Vec<Region>, Vec<[usize; 2]>, usize), String> {
    let rs = regions(&build_pd(gc));
    if rs.is_empty() {
        return Err("planar face construction failed".into());
    }
    let n = gc.crossings.len();
    if rs.len() != n / 2 + 1 {
        return Err("unexpected planar face count".into());
    }
    let mut own = vec![[usize::MAX; 2]; n + 1];
    for (i, r) in rs.iter().enumerate() {
        for &(a, o) in r {
            if a < 0 || a as usize > n {
                return Err("invalid region arc".into());
            }
            let slot = &mut own[a as usize][if o == 1 { 0 } else { 1 }];
            if *slot != usize::MAX {
                return Err("oriented arc has multiple face owners".into());
            }
            *slot = i;
        }
    }
    if own.iter().any(|a| a.contains(&usize::MAX)) {
        return Err("oriented arc has no face owner".into());
    }
    let ext = rs
        .iter()
        .enumerate()
        .filter(|(_, r)| {
            r.iter().map(|x| x.0).collect::<BTreeSet<_>>() == gc.endpoints.iter().copied().collect()
        })
        .map(|(i, _)| i)
        .collect::<Vec<_>>();
    if ext.len() != 1 {
        return Err("exterior face is not unique".into());
    }
    Ok((rs, own, ext[0]))
}
fn factor(
    source: &GaussCode,
    start: usize,
    end: usize,
    keep_left: bool,
    join_deleted: bool,
) -> Result<GaussCode, String> {
    let (rs, own, out) = face_data(source)?;
    let n = source.crossings.len();
    let mut d = Dsu::new(rs.len());
    if join_deleted {
        for arc in 0..=n {
            let retained = if keep_left { arc <= end } else { arc >= start };
            if !retained {
                d.union(own[arc][0], own[arc][1]);
            }
        }
    }
    let positions: Vec<usize> = if keep_left {
        (0..end).collect()
    } else {
        (start..end).collect()
    };
    if positions.is_empty() {
        return Err("empty factor".into());
    }
    let mut map = HashMap::new();
    let mut signs = Vec::new();
    let mut word = Vec::new();
    for &i in &positions {
        let x = source.crossings[i];
        let old = x.unsigned_abs() as usize;
        let v = if let Some(&v) = map.get(&old) {
            v
        } else {
            let v = map.len() + 1;
            map.insert(old, v);
            signs.push(source.signs[old - 1]);
            v
        };
        word.push(v as i32 * x.signum());
    }
    let mut temp = GaussCode {
        crossings: word,
        signs,
        endpoints: vec![],
    };
    let (fr, fo, _) = face_data_no_ext(&temp)?;
    let mut marked = BTreeSet::new();
    for arc in 0..=n {
        let retained = if keep_left { arc <= end } else { arc >= start };
        if retained {
            let na = if keep_left { arc } else { arc - start };
            for side in 0..2 {
                if d.root(own[arc][side]) == d.root(out) {
                    marked.insert(fo[na][side]);
                }
            }
        }
    }
    if marked.len() != 1 {
        return Err("ambiguous induced exterior".into());
    }
    let face = *marked.iter().next().unwrap();
    temp.endpoints = fr[face]
        .iter()
        .map(|x| x.0)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    Ok(normalize(temp))
}
fn induced_positions(
    source: &GaussCode,
    positions: &[usize],
    deleted: &[usize],
    join_deleted: bool,
) -> Result<GaussCode, String> {
    let (fr, own, out) = face_data(source)?;
    let n = source.crossings.len();
    let mut d = Dsu::new(fr.len());
    if join_deleted {
        for &arc in deleted {
            d.union(own[arc][0], own[arc][1]);
        }
    }
    let mut map = HashMap::new();
    let mut signs = Vec::new();
    let mut word = Vec::new();
    for &i in positions {
        let x = source.crossings[i];
        let old = x.unsigned_abs() as usize;
        let v = if let Some(&v) = map.get(&old) {
            v
        } else {
            let v = map.len() + 1;
            map.insert(old, v);
            signs.push(source.signs[old - 1]);
            v
        };
        word.push(v as i32 * x.signum());
    }
    let mut temp = GaussCode {
        crossings: word,
        signs,
        endpoints: vec![],
    };
    let (tf, to, _) = face_data_no_ext(&temp)?;
    let mut marked = BTreeSet::new();
    // Arc k maps to the number of retained crossing visits strictly before k.
    for arc in 0..=n {
        if deleted.contains(&arc) {
            continue;
        }
        let na = positions.partition_point(|&p| p < arc);
        for side in 0..2 {
            if d.root(own[arc][side]) == d.root(out) {
                marked.insert(to[na][side]);
            }
        }
    }
    if marked.len() != 1 {
        return Err("ambiguous induced exterior".into());
    }
    temp.endpoints = tf[*marked.iter().next().unwrap()]
        .iter()
        .map(|x| x.0)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    Ok(normalize(temp))
}
fn face_data_no_ext(gc: &GaussCode) -> Result<(Vec<Region>, Vec<[usize; 2]>, usize), String> {
    let n = gc.crossings.len();
    let rs = regions(&build_pd(gc));
    if rs.is_empty() || rs.len() != n / 2 + 1 {
        return Err("factor planar face construction failed".into());
    }
    let mut own = vec![[usize::MAX; 2]; n + 1];
    for (i, r) in rs.iter().enumerate() {
        for &(a, o) in r {
            let q = &mut own[a as usize][if o == 1 { 0 } else { 1 }];
            if *q != usize::MAX {
                return Err("duplicate factor face owner".into());
            }
            *q = i;
        }
    }
    if own.iter().any(|x| x.contains(&usize::MAX)) {
        return Err("missing factor face owner".into());
    }
    Ok((rs, own, 0))
}

pub fn certified_composite(
    gc: &GaussCode,
    data: &FactorData,
) -> Result<Option<CompositeWitness>, String> {
    certified_composite_with(gc, |factor| data.certifies(factor))
}

/// Reuse the validated planar split geometry with a caller-supplied exact
/// nontriviality predicate for both induced factors.
pub(crate) fn certified_composite_with<F>(
    gc: &GaussCode,
    mut nontrivial_factor: F,
) -> Result<Option<CompositeWitness>, String>
where
    F: FnMut(&GaussCode) -> bool,
{
    validate(gc)?;
    let gc = normalize(gc.clone());
    let n = gc.crossings.len();
    if n == 0 {
        return Ok(None);
    }
    let mut positions = HashMap::new();
    for (i, &x) in gc.crossings.iter().enumerate() {
        positions
            .entry(x.unsigned_abs())
            .or_insert_with(Vec::new)
            .push(i);
    }
    // Closed prefix split, with its joining arc a bridge in the planar map.
    for cut in 1..n {
        let leftlabels = gc.crossings[..cut]
            .iter()
            .map(|x| x.unsigned_abs())
            .collect::<BTreeSet<_>>();
        if leftlabels
            .iter()
            .any(|x| positions[x].iter().any(|&p| p >= cut))
        {
            continue;
        }
        let rightlabels = gc.crossings[cut..]
            .iter()
            .map(|x| x.unsigned_abs())
            .collect::<BTreeSet<_>>();
        if leftlabels.is_disjoint(&rightlabels) {
            if let Ok((_, own, _)) = face_data(&gc) {
                if own[cut][0] == own[cut][1] {
                    if let (Ok(a), Ok(b)) = (
                        factor(&gc, 0, cut, true, true),
                        factor(&gc, cut, n, false, true),
                    ) {
                        let admissible = a.endpoints.contains(&(a.crossings.len() as i32))
                            || b.endpoints.contains(&0);
                        if admissible && nontrivial_factor(&a) && nontrivial_factor(&b) {
                            return Ok(Some(CompositeWitness {
                                kind: "closed_prefix",
                                cut_start: 0,
                                cut_end: cut,
                                factor_a: a,
                                factor_b: b,
                            }));
                        }
                    }
                }
            }
        }
    }
    // Internal closed block; retain a replacement host arc while deleting the knot disk.
    for i in 0..n {
        for j in i + 1..n {
            if i == 0 || j == n {
                continue;
            }
            let labs = gc.crossings[i..j]
                .iter()
                .map(|x| x.unsigned_abs())
                .collect::<BTreeSet<_>>();
            if labs
                .iter()
                .any(|x| positions[x].iter().any(|&p| p < i || p >= j))
            {
                continue;
            }
            if !labs.is_disjoint(
                &gc.crossings[..i]
                    .iter()
                    .chain(&gc.crossings[j..])
                    .map(|x| x.unsigned_abs())
                    .collect(),
            ) {
                continue;
            }
            if let Ok((_, own, _)) = face_data(&gc) {
                if own[i][0] != own[j][0] || own[i][1] != own[j][1] {
                    continue;
                }
                let hostpos = (0..i).chain(j..n).collect::<Vec<_>>();
                let hostdel = ((i + 1)..j).collect::<Vec<_>>();
                let knotpos = (i..j).collect::<Vec<_>>();
                let knotdel = (0..=n).filter(|a| *a < i || *a > j).collect::<Vec<_>>();
                let host = induced_positions(&gc, &hostpos, &hostdel, false);
                let knot = induced_positions(&gc, &knotpos, &knotdel, true);
                if let (Ok(a), Ok(b)) = (host, knot) {
                    let knot_outer = b.endpoints.contains(&0)
                        && b.endpoints.contains(&(b.crossings.len() as i32));
                    if knot_outer && nontrivial_factor(&a) && nontrivial_factor(&b) {
                        return Ok(Some(CompositeWitness {
                            kind: "internal_block",
                            cut_start: i,
                            cut_end: j,
                            factor_a: a,
                            factor_b: b,
                        }));
                    }
                }
            }
        }
    }
    Ok(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn data(records: &[(&str, &str, &str, &str, &str)]) -> FactorData {
        let mut text = format!("#schema=knotoid-factor-invariants-v1\n#source_sha256={}\n#max_crossings=4\ngauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key\n", "0".repeat(64));
        for &(code, signs, exterior, loop_key, dbc_key) in records {
            text.push_str(&format!("{code}\t{signs}\t{exterior}\t{loop_key}\t{dbc_key}\n"));
        }
        FactorData::parse(text).unwrap()
    }

    #[test]
    fn sidecar_requires_exact_crossing_sign_pairs_and_canonical_polynomials() {
        let bad_pair = format!("#schema=knotoid-factor-invariants-v1\n#source_sha256={}\n#max_crossings=2\ngauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key\n1 1\t+\t0 2\t1=1/1\tv^1=1/1\n", "0".repeat(64));
        assert!(FactorData::parse(bad_pair).is_err());
        assert!(validate_poly_key("A^-10=1/1;A^-2=1/1").is_ok());
        assert!(validate_poly_key("A^-2=1/1;A^-10=1/1").is_err());
        assert!(validate_poly_key("1A^2=1/1").is_err());
        assert_eq!(validate_poly_key("1=1/1").unwrap(), PolyKey::TrivialLoop);
        assert_eq!(validate_poly_key("v^1=1/1").unwrap(), PolyKey::TrivialDbc);
    }

    #[test]
    fn trivial_factor_records_never_certify_a_composite() {
        let factors = data(&[("1 -1", "+", "0 1 2", "1=1/1", "v^1=1/1")]);
        let gc = GaussCode {
            crossings: vec![-1, -2, 2, 1],
            signs: vec![1, 1],
            endpoints: vec![0, 4],
        };
        assert_eq!(certified_composite(&gc, &factors).unwrap(), None);
    }

    #[test]
    fn unavailable_factor_records_are_inconclusive() {
        let factors = data(&[]);
        let gc = GaussCode {
            crossings: vec![-1, -2, 2, 1],
            signs: vec![1, 1],
            endpoints: vec![0, 4],
        };
        assert_eq!(certified_composite(&gc, &factors).unwrap(), None);
    }
}
