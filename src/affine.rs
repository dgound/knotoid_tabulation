//! Independent affine (W1/W2) coloring signatures.
use crate::GaussCode;
use std::collections::{BTreeSet, HashMap, HashSet};

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct AffineSignature {
    pub q: u8,
    pub point: Vec<u8>,
    pub basis: Vec<Vec<u8>>,
    pub multiplicity_exponent: usize,
    pub empty: bool,
}
impl AffineSignature {
    pub fn encode(&self) -> String {
        if self.empty {
            return format!("q{}:empty", self.q);
        }
        let b = self
            .basis
            .iter()
            .map(|v| {
                v.iter()
                    .map(|x| x.to_string())
                    .collect::<Vec<_>>()
                    .join(",")
            })
            .collect::<Vec<_>>()
            .join(";");
        format!(
            "q{}:p{}:b{}:e{}",
            self.q,
            self.point
                .iter()
                .map(|x| x.to_string())
                .collect::<Vec<_>>()
                .join(","),
            b,
            self.multiplicity_exponent
        )
    }
}

fn inv(a: u8, q: u8) -> u8 {
    (1..q).find(|x| (a * x) % q == 1).unwrap()
}
fn rref(mut a: Vec<Vec<u8>>, n: usize, q: u8) -> (Vec<Vec<u8>>, Vec<usize>) {
    let mut p = Vec::new();
    let mut r = 0;
    for c in 0..n {
        let k = (r..a.len()).find(|&i| a[i][c] % q != 0);
        if let Some(k) = k {
            a.swap(r, k);
            let z = inv(a[r][c] % q, q);
            for x in &mut a[r] {
                *x = (*x * z) % q;
            }
            for i in 0..a.len() {
                if i != r {
                    let z = a[i][c];
                    if z != 0 {
                        for j in c..=n {
                            a[i][j] = (a[i][j] + q - z * a[r][j] % q) % q;
                        }
                    }
                }
            }
            p.push(c);
            r += 1;
        }
    }
    (a, p)
}
fn faces(gc: &GaussCode) -> Result<(Vec<Vec<(usize, u8)>>, HashMap<(usize, u8), usize>), String> {
    let n = gc.signs.len();
    if gc.crossings.len() != 2 * n {
        return Err("crossing length".into());
    }
    if gc.endpoints.len() == 0 {
        return Err("missing exterior".into());
    }
    let mut over = vec![0; n + 1];
    let mut under = vec![0; n + 1];
    for (i, &x) in gc.crossings.iter().enumerate() {
        if x > 0 {
            over[x as usize] = i
        } else {
            under[-x as usize] = i
        }
    }
    let mut owner = HashMap::new();
    for c in 1..=n {
        let (oi, oo, ui, uo) = (over[c], over[c] + 1, under[c], under[c] + 1);
        let d = if gc.signs[c - 1] > 0 {
            vec![(oo, 0), (uo, 0), (oi, 1), (ui, 1)]
        } else {
            vec![(oo, 0), (ui, 1), (oi, 1), (uo, 0)]
        };
        for x in d {
            owner.insert(x, c);
        }
    }
    owner.insert((0, 0), 0);
    owner.insert((2 * n, 1), n + 1);
    let mut next = HashMap::new();
    for (&d, &_v) in &owner {
        let op = (d.0, 1 - d.1);
        let c = *owner.get(&op).ok_or("dart")?;
        let arr = if c == 0 {
            vec![op]
        } else if c == n + 1 {
            vec![op]
        } else {
            let (oi, ui) = (over[c], under[c]);
            if gc.signs[c - 1] > 0 {
                vec![(oi + 1, 0), (ui + 1, 0), (oi, 1), (ui, 1)]
            } else {
                vec![(oi + 1, 0), (ui, 1), (oi, 1), (ui + 1, 0)]
            }
        };
        let k = arr.iter().position(|x| *x == op).ok_or("rotation")?;
        next.insert(d, arr[(k + 1) % arr.len()]);
    }
    let mut fs = Vec::new();
    let mut seen = HashSet::new();
    for &d in owner.keys() {
        if seen.contains(&d) {
            continue;
        }
        let mut f = Vec::new();
        let mut x = d;
        while seen.insert(x) {
            f.push(x);
            x = *next.get(&x).ok_or("walk")?;
        }
        if x != d {
            return Err("face".into());
        }
        fs.push(f);
    }
    if fs.len() != n + 1 {
        return Err("face count".into());
    }
    let mut fid = HashMap::new();
    for (i, f) in fs.iter().enumerate() {
        for &d in f {
            fid.insert(d, i);
        }
    }
    Ok((fs, fid))
}

pub fn signature(gc: &GaussCode, q: u8) -> Result<AffineSignature, String> {
    if q != 3 && q != 5 {
        return Err("unsupported field".into());
    }
    let n = gc.signs.len();
    if gc.crossings.len() != 2 * n {
        return Err("invalid Gauss code".into());
    }
    if gc.signs.iter().any(|&s| s != 1 && s != -1) {
        return Err("invalid crossing sign".into());
    }
    for c in 1..=n {
        if gc.crossings.iter().filter(|&&x| x == c as i32).count() != 1
            || gc.crossings.iter().filter(|&&x| x == -(c as i32)).count() != 1
        {
            return Err("invalid crossing labels".into());
        }
    }
    let (fs, fid) = faces(gc)?;
    let ext = gc.endpoints.iter().copied().collect::<BTreeSet<_>>();
    let matches: Vec<_> = fs
        .iter()
        .enumerate()
        .filter(|(_, f)| f.iter().map(|x| x.0 as i32).collect::<BTreeSet<_>>() == ext)
        .map(|(i, _)| i)
        .collect();
    if matches.len() != 1 {
        return Err("invalid exterior".into());
    }
    let arcs = 2 * n + 1;
    let nv = arcs + fs.len();
    let mut rows = Vec::new();
    let mut add = |v: Vec<(usize, i32)>, rhs: i32| {
        let mut r = vec![0u8; nv + 1];
        for (j, c) in v {
            r[j] = (r[j] + (c.rem_euclid(q as i32) as u8)) % q;
        }
        r[nv] = rhs.rem_euclid(q as i32) as u8;
        rows.push(r)
    };
    for c in 1..=n {
        let x = gc
            .crossings
            .iter()
            .position(|v| *v == -(c as i32))
            .ok_or("pair")?;
        let y = gc
            .crossings
            .iter()
            .position(|v| *v == c as i32)
            .ok_or("pair")?;
        if q == 3 {
            add(
                vec![(x + 1, 1), (x, -1)],
                if gc.signs[c - 1] > 0 { 1 } else { -1 },
            );
            add(
                vec![(y + 1, 1), (x, 1), (y, 1)],
                if gc.signs[c - 1] > 0 { 1 } else { 2 },
            );
        } else {
            add(
                vec![
                    (x + 1, 1),
                    (x, -4),
                    (y, -if gc.signs[c - 1] > 0 { 3 } else { 4 }),
                ],
                0,
            );
            add(
                vec![(y + 1, 1), (y, -if gc.signs[c - 1] > 0 { 2 } else { 3 })],
                0,
            );
        }
    }
    for a in 0..arcs {
        add(
            vec![(arcs + fid[&(a, 0)], 1), (arcs + fid[&(a, 1)], 1), (a, -1)],
            0,
        );
    }
    let (rr, piv) = rref(rows, nv, q);
    if rr
        .iter()
        .any(|r| r[..nv].iter().all(|x| *x == 0) && r[nv] != 0)
    {
        return Ok(AffineSignature {
            q,
            point: vec![],
            basis: vec![],
            multiplicity_exponent: 0,
            empty: true,
        });
    }
    let mut point = vec![0u8; nv];
    for (i, &p) in piv.iter().enumerate() {
        point[p] = rr[i][nv];
    }
    let mut basis = Vec::new();
    for c in 0..nv {
        if !piv.contains(&c) {
            let mut v = vec![0u8; nv];
            v[c] = 1;
            for (i, &p) in piv.iter().enumerate() {
                v[p] = (q - rr[i][c] % q) % q;
            }
            basis.push(v)
        }
    }
    let proj = [
        arcs + matches[0],
        arcs + fid[&(0, 0)],
        0,
        arcs + fid[&(arcs - 1, 1)],
        arcs - 1,
    ];
    let mut p = proj.iter().map(|&i| point[i]).collect::<Vec<_>>();
    let mut b = basis
        .iter()
        .map(|v| proj.iter().map(|&i| v[i]).collect::<Vec<_>>())
        .collect::<Vec<_>>();
    let (br, _bp) = rref(
        b.iter()
            .map(|v| {
                let mut x = v.clone();
                x.push(0);
                x
            })
            .collect(),
        5,
        q,
    );
    b = br
        .into_iter()
        .filter(|r| r[..5].iter().any(|x| *x != 0))
        .map(|r| r[..5].to_vec())
        .collect();
    for r in &b {
        for j in 0..5 {
            if r[j] != 0 {
                let z = p[j];
                for k in j..5 {
                    p[k] = (p[k] + q - z * r[k] % q) % q;
                }
                break;
            }
        }
    }
    b.sort();
    let exponent = basis.len().saturating_sub(b.len());
    Ok(AffineSignature {
        q,
        point: p,
        basis: b,
        multiplicity_exponent: exponent,
        empty: false,
    })
}

/// Joint q=3/q=5 signatures for the four or eight symmetry images.
pub fn orbit_signature(
    gc: &GaussCode,
    involution: bool,
) -> Result<Vec<(AffineSignature, AffineSignature)>, String> {
    // Validate before constructing transforms: reversal assumes a valid label set.
    let _ = signature(gc, 3)?;
    let _ = signature(gc, 5)?;
    let mut images = vec![
        gc.clone(),
        crate::mirror(gc),
        crate::reverse_direction(gc),
        crate::reverse_direction(&crate::mirror(gc)),
    ];
    if involution {
        let s = crate::change_sign(gc);
        let ms = crate::mir_sym(gc);
        images.extend([
            s.clone(),
            crate::reverse_direction(&s),
            ms.clone(),
            crate::reverse_direction(&ms),
        ]);
    }
    let mut out = Vec::new();
    for g in images {
        out.push((signature(&g, 3)?, signature(&g, 5)?));
    }
    out.sort();
    out.dedup();
    Ok(out)
}
