//! Positive-only exact-prefix certificates for spherical knotoid composites.
use crate::{sphere, GaussCode};
use std::{collections::BTreeMap, fs, path::Path};
const MAX_BYTES: u64 = 32 * 1024 * 1024;
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SphereCompositeWitness {
    pub kind: &'static str,
    pub cut_start: usize,
    pub cut_end: usize,
    /// Retained alias for the historical prefix witness format.
    pub cut: usize,
    pub factor_a: GaussCode,
    pub factor_b: GaussCode,
    pub factor_a_arrow_key: String,
    pub factor_b_arrow_key: String,
    pub source_key: String,
}
#[derive(Clone, Debug)]
pub struct SphereFactorData {
    pub bytes: String,
    pub source_sha256: String,
    pub max_crossings: usize,
    index: BTreeMap<(Vec<i32>, Vec<i32>), String>,
}
impl SphereFactorData {
    pub fn load(path: impl AsRef<Path>) -> Result<Self, String> {
        let b = fs::read(path).map_err(|e| format!("cannot read spherical factor data: {e}"))?;
        if b.len() as u64 > MAX_BYTES {
            return Err("spherical factor data exceeds 32 MiB limit".into());
        }
        Self::parse(
            String::from_utf8(b)
                .map_err(|_| "spherical factor data is not UTF-8")?
                .to_owned(),
        )
    }
    pub fn parse(bytes: String) -> Result<Self, String> {
        if bytes.len() as u64 > MAX_BYTES {
            return Err("spherical factor data exceeds 32 MiB limit".into());
        }
        let mut l = bytes.lines();
        if l.next() != Some("#schema=knotoid-sphere-factor-invariants-v1") {
            return Err("unsupported spherical factor data schema".into());
        }
        let source_sha256 = l
            .next()
            .and_then(|x| x.strip_prefix("#source_sha256="))
            .ok_or("missing spherical factor source hash")?
            .to_owned();
        if source_sha256.len() != 64 || !source_sha256.bytes().all(|x| x.is_ascii_hexdigit()) {
            return Err("invalid spherical factor source hash".into());
        }
        let bound = l
            .next()
            .and_then(|x| x.strip_prefix("#max_crossings="))
            .ok_or("invalid spherical factor crossing bound")?;
        let max_crossings: usize = bound
            .parse()
            .map_err(|_| "invalid spherical factor crossing bound")?;
        if max_crossings.to_string() != bound {
            return Err("noncanonical spherical factor crossing bound".into());
        }
        if l.next() != Some("gauss_code\tcrossing_signs\tarrow_orbit_key") {
            return Err("invalid spherical factor data header".into());
        }
        let mut index = BTreeMap::new();
        for (offset, line) in l.enumerate() {
            if line.is_empty() {
                continue;
            }
            let f: Vec<_> = line.split('\t').collect();
            if f.len() != 3 {
                return Err(format!(
                    "spherical factor record {} must have three fields",
                    offset + 5
                ));
            }
            let g = parse_sphere_code(f[0], f[1])
                .map_err(|e| format!("spherical factor record {}: {e}", offset + 5))?;
            if g.signs.len() > max_crossings {
                return Err("spherical factor exceeds declared crossing bound".into());
            }
            validate_arrow_key(f[2])
                .map_err(|e| format!("spherical factor record {}: {e}", offset + 5))?;
            if canonical_arrow_orbit_key(f[2])? != f[2] {
                return Err(format!("spherical factor record {}: arrow_orbit_key is not canonical under A inversion",offset+5));
            }
            for (_, image) in sphere::symmetry_images(&g, true) {
                let k = code_key(&image);
                if let Some(prior) = index.get(&k) {
                    if prior != f[2] {
                        return Err("spherical symmetry orbit has conflicting arrow keys".into());
                    }
                } else {
                    index.insert(k, f[2].to_owned());
                }
            }
        }
        Ok(Self {
            bytes,
            source_sha256,
            max_crossings,
            index,
        })
    }
    fn arrow_key(&self, g: &GaussCode) -> Option<&str> {
        self.index
            .get(&code_key(&sphere::canonical(g)))
            .map(String::as_str)
    }
}
fn code_key(g: &GaussCode) -> (Vec<i32>, Vec<i32>) {
    (g.crossings.clone(), g.signs.clone())
}
fn parse_sphere_code(v: &str, s: &str) -> Result<GaussCode, String> {
    let crossings = if v.trim().is_empty() || v.trim() == "empty_diagram" {
        vec![]
    } else {
        v.split_whitespace()
            .map(|x| {
                x.parse::<i32>()
                    .map_err(|_| "invalid crossing visit".to_owned())
            })
            .collect::<Result<Vec<_>, _>>()?
    };
    let signs = s
        .chars()
        .map(|x| match x {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err("invalid crossing sign".to_owned()),
        })
        .collect::<Result<Vec<_>, _>>()?;
    let g = GaussCode {
        crossings,
        signs,
        endpoints: vec![0],
    };
    sphere::validate(&g)?;
    Ok(sphere::canonical(&g))
}
type ArrowTerm = (Vec<(String, i32)>, i128, i128);
fn parse_arrow_terms(key: &str) -> Result<Vec<ArrowTerm>, String> {
    if key == "0" {
        return Ok(Vec::new());
    }
    if key.is_empty() {
        return Err("empty arrow key".into());
    }
    let mut out: Vec<ArrowTerm> = Vec::new();
    for term in key.split(';') {
        let (mono, coeff) = term.split_once('=').ok_or("malformed arrow key")?;
        let mut vars = Vec::<(String, i32)>::new();
        if mono != "1" {
            for item in mono.split(',') {
                let (name, exp_text) = item.split_once('^').ok_or("malformed arrow monomial")?;
                if name.is_empty()
                    || !name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
                    || (!name.as_bytes()[0].is_ascii_alphabetic() && name.as_bytes()[0] != b'_')
                {
                    return Err("invalid arrow variable".into());
                }
                let exp: i32 = exp_text.parse().map_err(|_| "invalid arrow exponent")?;
                if exp == 0 || exp.to_string() != exp_text {
                    return Err("noncanonical arrow exponent".into());
                }
                vars.push((name.to_owned(), exp));
            }
            if vars.windows(2).any(|w| w[0].0 >= w[1].0)
                || vars
                    .iter()
                    .map(|(n, e)| format!("{n}^{e}"))
                    .collect::<Vec<_>>()
                    .join(",")
                    != mono
            {
                return Err("noncanonical arrow monomial".into());
            }
        }
        let (num, den) = coeff.split_once('/').ok_or("malformed arrow coefficient")?;
        let n: i128 = num.parse().map_err(|_| "invalid arrow numerator")?;
        let d: i128 = den.parse().map_err(|_| "invalid arrow denominator")?;
        if d <= 0
            || n == 0
            || gcd(n.unsigned_abs(), d as u128) != 1
            || n.to_string() != num
            || d.to_string() != den
        {
            return Err("noncanonical arrow coefficient".into());
        }
        let parsed = (vars, n, d);
        if out.last().is_some_and(|prior| prior >= &parsed) {
            return Err("unsorted or duplicate arrow terms".into());
        }
        out.push(parsed);
    }
    Ok(out)
}
fn validate_arrow_key(key: &str) -> Result<(), String> {
    parse_arrow_terms(key).map(|_| ())
}
fn serialize_arrow_terms(terms: &[ArrowTerm]) -> String {
    terms
        .iter()
        .map(|(vars, n, d)| {
            let mono = if vars.is_empty() {
                "1".to_owned()
            } else {
                vars.iter()
                    .map(|(name, e)| format!("{name}^{e}"))
                    .collect::<Vec<_>>()
                    .join(",")
            };
            format!("{mono}={n}/{d}")
        })
        .collect::<Vec<_>>()
        .join(";")
}
fn canonical_arrow_orbit_key(key: &str) -> Result<String, String> {
    if key == "0" {
        return Ok(key.to_owned());
    }
    let direct = parse_arrow_terms(key)?;
    let mut mirror = direct.clone();
    for (vars, _, _) in &mut mirror {
        for (name, exp) in vars.iter_mut() {
            if name == "A" {
                *exp = exp
                    .checked_neg()
                    .ok_or("arrow exponent overflow under A inversion")?;
            }
        }
    }
    mirror.sort();
    if direct <= mirror {
        Ok(key.to_owned())
    } else {
        Ok(serialize_arrow_terms(&mirror))
    }
}
fn gcd(mut a: u128, mut b: u128) -> u128 {
    while b != 0 {
        let r = a % b;
        a = b;
        b = r
    }
    a
}
fn factor(src: &GaussCode, visits: &[i32]) -> Result<GaussCode, String> {
    let mut labels = BTreeMap::new();
    let mut signs = Vec::new();
    let mut crossings = Vec::new();
    for &x in visits {
        let old = x.unsigned_abs() as usize;
        let next = if let Some(&v) = labels.get(&old) {
            v
        } else {
            let v = labels.len() as i32 + 1;
            labels.insert(old, v);
            signs.push(src.signs[old - 1]);
            v
        };
        crossings.push(if x < 0 { -next } else { next })
    }
    let g = GaussCode {
        crossings,
        signs,
        endpoints: vec![0],
    };
    sphere::validate(&g)?;
    Ok(sphere::canonical(&g))
}
/// A miss is inconclusive; only an exact split plus two indexed nontrivial keys yields positive.
pub fn certified_sphere_composite(
    gc: &GaussCode,
    data: &SphereFactorData,
) -> Result<Option<SphereCompositeWitness>, String> {
    sphere::validate(gc)?;
    let g = sphere::canonical(gc);
    let n = g.crossings.len();
    if n < 4 {
        return Ok(None);
    }
    let mut pos = BTreeMap::<u32, Vec<usize>>::new();
    for (i, &x) in g.crossings.iter().enumerate() {
        pos.entry(x.unsigned_abs()).or_default().push(i)
    }
    let source_key = format!(
        "{}\t{}",
        g.crossings
            .iter()
            .map(i32::to_string)
            .collect::<Vec<_>>()
            .join(" "),
        g.signs
            .iter()
            .map(|&s| if s == 1 { '+' } else { '-' })
            .collect::<String>()
    );
    for cut in 2..=n - 2 {
        if !g.crossings[..cut]
            .iter()
            .all(|x| pos[&x.unsigned_abs()].iter().all(|&i| i < cut))
        {
            continue;
        }
        let Ok(a) = factor(&g, &g.crossings[..cut]) else {
            continue;
        };
        let Ok(b) = factor(&g, &g.crossings[cut..]) else {
            continue;
        };
        let Some(ka) = data.arrow_key(&a) else {
            continue;
        };
        let Some(kb) = data.arrow_key(&b) else {
            continue;
        };
        if ka == "1=1/1" || kb == "1=1/1" {
            continue;
        }
        return Ok(Some(SphereCompositeWitness {
            kind: "closed_prefix",
            cut_start: 0,
            cut_end: cut,
            cut,
            factor_a: a,
            factor_b: b,
            factor_a_arrow_key: ka.into(),
            factor_b_arrow_key: kb.into(),
            source_key,
        }));
    }
    let Some(planar) = crate::composite::certified_composite_with(&g, |factor| {
        data.arrow_key(factor).is_some_and(|key| key != "1=1/1")
    })? else {
        return Ok(None);
    };
    let factor_key = |factor: &GaussCode| -> Result<String, String> {
        data.arrow_key(factor)
            .map(str::to_owned)
            .ok_or_else(|| "certified planar factor is missing from spherical Arrow data".into())
    };
    let factor_a_arrow_key = factor_key(&planar.factor_a)?;
    let factor_b_arrow_key = factor_key(&planar.factor_b)?;
    Ok(Some(SphereCompositeWitness {
        kind: planar.kind,
        cut_start: planar.cut_start,
        cut_end: planar.cut_end,
        cut: planar.cut_end,
        factor_a: sphere::canonical(&planar.factor_a),
        factor_b: sphere::canonical(&planar.factor_b),
        factor_a_arrow_key,
        factor_b_arrow_key,
        source_key,
    }))
}
#[cfg(test)]
mod tests {
    use super::*;
    fn d(rows: &str) -> SphereFactorData {
        SphereFactorData::parse(format!("#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={}\n#max_crossings=6\ngauss_code\tcrossing_signs\tarrow_orbit_key\n{rows}","a".repeat(64))).unwrap()
    }
    fn two_one() -> (&'static str, &'static str) {
        ("-1 2 1 -2", "--")
    }
    fn three_two() -> (&'static str, &'static str) {
        ("-1 2 -3 1 3 -2", "-++")
    }
    #[test]
    fn two_2_1_factors_certify_positive() {
        let (v, s) = two_one();
        let data = d(&format!("{v}\t{s}\tL1^1=1/1\n"));
        let source = parse_sphere_code("-1 2 1 -2 -3 4 3 -4", "----").unwrap();
        let w = certified_sphere_composite(&source, &data).unwrap().unwrap();
        assert_eq!(w.cut, 4);
        assert_eq!(w.factor_a.signs, [-1, -1]);
        assert_eq!(w.factor_b.signs, [-1, -1]);
    }
    #[test]
    fn trivial_one_curl_and_missing_factor_do_not_certify() {
        let (v, s) = two_one();
        let data = d(&format!("{v}\t{s}\tL1^1=1/1\n"));
        let composite = parse_sphere_code("-1 2 1 -2 -3 4 -5 3 5 -4", "---++").unwrap();
        assert!(certified_sphere_composite(&composite, &data)
            .unwrap()
            .is_none());
        let trivial = parse_sphere_code("-1 1 -2 3 2 -3", "---").unwrap();
        let both = d(&format!("{v}\t{s}\tL1^1=1/1\n-1 1\t-\t1=1/1\n"));
        assert!(certified_sphere_composite(&trivial, &both)
            .unwrap()
            .is_none());
    }
    #[test]
    fn closed_prefix_relabels_and_transports_factor_signs() {
        let (v, s) = two_one();
        let (t, ts) = three_two();
        let data = d(&format!("{v}\t{s}\tL1^1=1/1\n{t}\t{ts}\tL2^1=1/1\n"));
        let source = parse_sphere_code("-1 2 1 -2 -3 4 -5 3 5 -4", "---++").unwrap();
        let w = certified_sphere_composite(&source, &data).unwrap().unwrap();
        assert_eq!(w.kind, "closed_prefix");
        assert_eq!((w.cut_start, w.cut_end), (0, 4));
        assert_eq!(w.cut, 4);
        assert_eq!(w.factor_b.signs, [-1, 1, 1]);
        assert_eq!(w.factor_b_arrow_key, "L2^1=1/1");
    }
    #[test]
    fn internal_trefoil_block_in_a_two_one_host_certifies() {
        let data = d(
            "-1 2 1 -2\t--\tL1^1=1/1\n-1 2 -3 1 -2 3\t---\tL2^1=1/1\n",
        );
        // Insert the closed trefoil word between visits of the 2_1 host.
        let source = parse_sphere_code(
            "-1 3 -4 5 -3 4 -5 2 1 -2",
            "-----",
        )
        .unwrap();
        let w = certified_sphere_composite(&source, &data)
            .unwrap()
            .expect("internal knot block should be certified");
        assert_eq!(w.kind, "internal_block");
        assert_eq!((w.cut_start, w.cut_end), (1, 7));
        assert_eq!(w.factor_a.signs.len(), 2);
        assert_eq!(w.factor_b.signs.len(), 3);
        assert_ne!(w.factor_a_arrow_key, "1=1/1");
        assert_ne!(w.factor_b_arrow_key, "1=1/1");

        let missing_trefoil = d("-1 2 1 -2\t--\tL1^1=1/1\n");
        assert!(certified_sphere_composite(&source, &missing_trefoil)
            .unwrap()
            .is_none());
        let trivial_trefoil_key = d(
            "-1 2 1 -2\t--\tL1^1=1/1\n-1 2 -3 1 -2 3\t---\t1=1/1\n",
        );
        assert!(certified_sphere_composite(&source, &trivial_trefoil_key)
            .unwrap()
            .is_none());
    }
    #[test]
    fn empty_code_and_a_inversion_key_are_strictly_supported() {
        let x = d("empty_diagram\t\t1=1/1\n");
        assert!(x.index.contains_key(&(vec![], vec![])));
        assert!(SphereFactorData::parse(format!("#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={}\n#max_crossings=1\ngauss_code\tcrossing_signs\tarrow_orbit_key\n-1 1\t-\tA^4=1/1\n","a".repeat(64))).is_err());
    }
}
