//! Knotoid classification core — Rust port of gen_final_py3.py (plane branch).
//!
//! Phase 1: leaf functions (parse/format, build_pd, regions, symmetries,
//! compare_gc). Every function is a faithful port verified against the Python
//! reference via the `dump` mode and the 660-diagram equivalence corpus.

use rustc_hash::{FxHashMap, FxHashSet};
use std::collections::HashMap;
pub mod affine;
pub mod composite;
pub mod rules;
pub mod separations;
pub mod simplify;
pub mod sphere;
pub mod sphere_composite;

/// A Gauss code: crossing sequence, per-crossing signs (indexed by label-1),
/// and `endpoints`, the arcs incident to the designated planar exterior face.
/// The field name is historical: it does not mean the leg/head arcs. For a
/// diagram with `2n` visits, the actual leg/head arcs are `0` and `2n`.
/// `signs[k-1]` is the sign (+1/-1) of crossing label `k`.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct GaussCode {
    pub crossings: Vec<i32>,
    pub signs: Vec<i32>,
    pub endpoints: Vec<i32>,
}

impl GaussCode {
    /// Port of `str_to_gcode`: "c1 c2 ...\t+-+...\te1 e2 ...".
    pub fn parse(s: &str) -> GaussCode {
        let mut parts = s.split('\t');
        let crossings: Vec<i32> = parts
            .next()
            .unwrap_or("")
            .split(' ')
            .filter(|t| !t.is_empty())
            .map(|t| t.parse().unwrap())
            .collect();
        let signs: Vec<i32> = parts
            .next()
            .unwrap_or("")
            .chars()
            .filter_map(|c| match c {
                '+' => Some(1),
                '-' => Some(-1),
                _ => None,
            })
            .collect();
        let endpoints: Vec<i32> = parts
            .next()
            .unwrap_or("")
            .split(' ')
            .filter(|t| !t.is_empty())
            .map(|t| t.parse().unwrap())
            .collect();
        GaussCode {
            crossings,
            signs,
            endpoints,
        }
    }

    /// Port of `gcode_to_str`.
    pub fn format(&self) -> String {
        if self.crossings.is_empty() && self.signs.is_empty() && self.endpoints == [0] {
            return "empty_diagram".to_string();
        }
        let cross: Vec<String> = self.crossings.iter().map(|x| x.to_string()).collect();
        let signs: String = self
            .signs
            .iter()
            .map(|&s| if s == 1 { '+' } else { '-' })
            .collect();
        let ends: Vec<String> = self.endpoints.iter().map(|x| x.to_string()).collect();
        format!("{}\t{}\t{}", cross.join(" "), signs, ends.join(" "))
    }
}

/// Port of `build_pd`: returns the planar-diagram code as rows of 4 arc indices.
pub fn build_pd(gc: &GaussCode) -> Vec<[i32; 4]> {
    let n = gc.crossings.len();
    let mut pd: Vec<[i32; 4]> = Vec::new();
    let mut checked: Vec<bool> = Vec::new();
    // index_map: value -> position (last occurrence wins, matching the Python
    // dict comprehension; values are unique in a valid Gauss code).
    let mut index_map: FxHashMap<i32, i32> = FxHashMap::default();
    for (idx, &val) in gc.crossings.iter().enumerate() {
        index_map.insert(val, idx as i32);
    }
    let max_label = gc.crossings.iter().map(|x| x.abs()).max().unwrap_or(0);
    checked.resize((max_label + 1) as usize, false);

    for x in 0..n {
        let gc_x = gc.crossings[x];
        let abs_gc_x = gc_x.abs();
        if !checked[abs_gc_x as usize] {
            let inv = *index_map
                .get(&(-gc_x))
                .unwrap_or_else(|| panic!("missing inverse for {}", gc_x));
            let sign = gc.signs[(abs_gc_x - 1) as usize];
            let xi = x as i32;
            if gc_x > 0 && sign == 1 {
                pd.push([inv, xi + 1, inv + 1, xi]);
            } else if gc_x > 0 && sign == -1 {
                pd.push([inv, xi, inv + 1, xi + 1]);
            } else if gc_x < 0 && sign == 1 {
                pd.push([xi, inv + 1, xi + 1, inv]);
            } else if gc_x < 0 && sign == -1 {
                pd.push([xi, inv, xi + 1, inv + 1]);
            }
            checked[abs_gc_x as usize] = true;
        }
    }
    pd
}

/// Result of `regions`: each region is a list of (arc, orientation) pairs.
pub type Region = Vec<(i32, i32)>;

/// Port of `regions`. Returns an empty Vec if more than 2 endpoints are found
/// (matching the Python "too many endpoints" guard).
pub fn regions(pd: &[[i32; 4]]) -> Vec<Region> {
    let mut checked: FxHashSet<(usize, usize)> = FxHashSet::default();
    let mut regionlist: Vec<Region> = Vec::new();
    let mut nb_endpoints = 0;

    // value -> list of (i, k) positions, insertion-ordered (Vec preserves order).
    let mut value_positions: FxHashMap<i32, Vec<(usize, usize)>> = FxHashMap::default();
    for i in 0..pd.len() {
        for k in 0..4 {
            value_positions.entry(pd[i][k]).or_default().push((i, k));
        }
    }

    for i in 0..pd.len() {
        for k in 0..4 {
            if !checked.contains(&(i, k)) {
                let mut region: Region = Vec::new();
                let mut i1 = i;
                let mut k1 = k;
                loop {
                    checked.insert((i1, k1));
                    if pd[i1][k1] > pd[i1][(k1 + 2) % 4] {
                        region.push((pd[i1][k1], 1));
                    } else {
                        region.push((pd[i1][k1], -1));
                    }

                    let mut found = false;
                    let val = pd[i1][k1];
                    if let Some(positions) = value_positions.get(&val) {
                        for &(j, l) in positions {
                            if !(i1 == j && k1 == l) {
                                i1 = j;
                                k1 = (l + 1) % 4;
                                found = true;
                                break;
                            }
                        }
                    }

                    if !found {
                        nb_endpoints += 1;
                        if pd[i1][k1] > pd[i1][(k1 + 2) % 4] {
                            region.push((pd[i1][k1], -1));
                        } else {
                            region.push((pd[i1][k1], 1));
                        }
                        if nb_endpoints > 2 {
                            // "too many endpoints" -> invalid diagram
                            return Vec::new();
                        }
                        k1 = (k1 + 1) % 4;
                    }
                    if i1 == i && k1 == k {
                        break;
                    }
                }
                regionlist.push(region);
            }
        }
    }
    regionlist
}

/// Port of `sign_outside`: the region whose arc-set equals the designated
/// exterior arc set stored in `GaussCode::endpoints`.
pub fn sign_outside(gc: &GaussCode, the_regions: &[Region]) -> Region {
    use std::collections::HashSet;
    let ends: HashSet<i32> = gc.endpoints.iter().copied().collect();
    for region in the_regions {
        let arcset: HashSet<i32> = region.iter().map(|m| m.0).collect();
        if ends == arcset {
            return region.clone();
        }
    }
    Vec::new()
}

/// Port of `change_sign`: flip every crossing sign.
pub fn change_sign(gc: &GaussCode) -> GaussCode {
    let mut newgc = gc.clone();
    for s in newgc.signs.iter_mut() {
        *s = if *s == 1 { -1 } else { 1 };
    }
    newgc
}

/// Port of `mirror`: negate crossing values, then flip signs.
pub fn mirror(gc: &GaussCode) -> GaussCode {
    let mut newgc = gc.clone();
    for v in newgc.crossings.iter_mut() {
        *v = -*v;
    }
    change_sign(&newgc)
}

/// Port of `mir_sym`: negate crossing values only.
pub fn mir_sym(gc: &GaussCode) -> GaussCode {
    let mut newgc = gc.clone();
    for v in newgc.crossings.iter_mut() {
        *v = -*v;
    }
    newgc
}

/// Port of `subst_first`: reverse the crossing sequence and relabel crossings
/// by first-appearance order, rebuilding the signs accordingly.
fn subst_first(gc: &mut GaussCode) {
    let mut temp: Vec<i32> = gc.crossings.iter().rev().copied().collect();

    // Rebuild signs in order of first appearance in the reversed sequence.
    let mut checked: Vec<i32> = Vec::new();
    let mut rev_sign: Vec<i32> = Vec::new();
    for &t in &temp {
        let a = t.abs();
        if !checked.contains(&a) {
            rev_sign.push(gc.signs[(a - 1) as usize]);
            checked.push(a);
        }
    }
    gc.signs = rev_sign;

    // Renumber labels 1,2,3,... by first appearance (checked.index + 1).
    let mut order: Vec<i32> = Vec::new();
    for t in temp.iter_mut() {
        let a = t.abs();
        if !order.contains(&a) {
            order.push(a);
        }
        let new_label = (order.iter().position(|&v| v == a).unwrap() + 1) as i32;
        *t = if *t < 0 { -new_label } else { new_label };
    }
    gc.crossings = temp;
}

/// Port of `subst_last`: map endpoint e -> (2*max_num - e).
fn subst_last(gc: &mut GaussCode, max_num: i32) {
    for e in gc.endpoints.iter_mut() {
        *e = 2 * max_num - *e;
    }
}

/// Port of `reverse_direction`.
pub fn reverse_direction(gc: &GaussCode) -> GaussCode {
    if gc.crossings.is_empty() {
        return gc.clone();
    }
    let mut newgc = gc.clone();
    newgc.endpoints.reverse();
    let max_num = *newgc.crossings.iter().max().unwrap();
    subst_first(&mut newgc);
    subst_last(&mut newgc, max_num);
    newgc
}

/// Port of `renumber`: relabel crossings 1,2,3,... by first appearance.
pub fn renumber(mut temp: Vec<i32>) -> Vec<i32> {
    let mut map: HashMap<i32, i32> = HashMap::new();
    for v in temp.iter_mut() {
        let a = v.abs();
        let next = map.len() as i32 + 1;
        let label = *map.entry(a).or_insert(next);
        *v = if *v < 0 { -label } else { label };
    }
    temp
}

/// Port of `search_R1`: crossing labels of removable monogon loops.
/// Returned sorted (matches the canonicalized set in the harness).
pub fn search_r1(gc: &GaussCode, the_regions: &[Region]) -> Vec<i32> {
    use std::collections::HashSet;
    let mut loops: HashSet<i32> = HashSet::new();
    for x in the_regions {
        if x.len() == 1 {
            let arc = x[0].0; // x[0][0]
            if !(gc.endpoints.len() == 1 && gc.endpoints[0] == arc) {
                loops.insert(gc.crossings[(arc - 1) as usize]);
            }
        }
    }
    let mut v: Vec<i32> = loops.into_iter().collect();
    v.sort();
    v
}

/// Port of `search_R2` (the optimized form): valid R2 moves as
/// [i, i+1, idx_i, idx_ip1]. `loop_labels` is the set from `search_R1`.
pub fn search_r2(gc: &GaussCode, loop_labels: &[i32], the_regions: &[Region]) -> Vec<[i32; 4]> {
    use std::collections::HashSet;
    let mut found: Vec<[i32; 4]> = Vec::new();
    let outside_region: HashSet<i32> = gc.endpoints.iter().copied().collect();
    let candidate: Vec<HashSet<i32>> = the_regions
        .iter()
        .filter(|r| r.len() == 2)
        .map(|r| r.iter().map(|m| m.0).collect())
        .collect();
    let loopset: HashSet<i32> = loop_labels.iter().copied().collect();
    let index_map: FxHashMap<i32, i32> = gc
        .crossings
        .iter()
        .enumerate()
        .map(|(idx, &v)| (v, idx as i32))
        .collect();
    let mut checked: FxHashSet<(i32, i32)> = FxHashSet::default();
    let n = gc.crossings.len();
    let key = |a: i32, b: i32| if a <= b { (a, b) } else { (b, a) };

    for i in 0..n.saturating_sub(1) {
        let ci = gc.crossings[i];
        let cip1 = gc.crossings[i + 1];
        let pair = key(ci.abs(), cip1.abs());
        if loopset.contains(&cip1.abs()) {
            checked.insert(pair);
        }
        if checked.contains(&pair) {
            continue;
        }
        let delta = cip1 - ci;
        if delta != 1 && delta != -1 {
            continue;
        }
        let idx_i = match index_map.get(&(-ci)) {
            Some(&v) => v,
            None => continue,
        };
        let idx_ip1 = match index_map.get(&(-cip1)) {
            Some(&v) => v,
            None => continue,
        };
        let offset = idx_ip1 - idx_i;
        if offset == 1 || offset == -1 {
            let mut arc_pair: HashSet<i32> = HashSet::new();
            arc_pair.insert(i as i32 + 1);
            arc_pair.insert(idx_i.max(idx_ip1));
            if arc_pair != outside_region {
                for region in &candidate {
                    if &arc_pair == region {
                        found.push([i as i32, i as i32 + 1, idx_i, idx_ip1]);
                    }
                }
            }
            checked.insert(pair);
        }
    }
    found
}

/// Port of `remove_R1`.
pub fn remove_r1(gc: &GaussCode, loop_label: i32) -> GaussCode {
    let mut newgc = gc.clone();
    let tloop = loop_label.abs();
    let t = (tloop - 1) as usize;
    newgc.signs = newgc.signs[..t]
        .iter()
        .chain(newgc.signs[t + 1..].iter())
        .copied()
        .collect();
    let arc = gc.crossings.iter().position(|&v| v == tloop).unwrap() as i32;
    if let Some(p) = newgc.endpoints.iter().position(|&e| e == arc) {
        newgc.endpoints.remove(p);
    }
    if let Some(p) = newgc.endpoints.iter().position(|&e| e == arc + 1) {
        newgc.endpoints.remove(p);
    }
    if newgc.endpoints.is_empty() {
        newgc.endpoints = vec![0];
    } else {
        for e in newgc.endpoints.iter_mut() {
            if *e > arc {
                *e -= 2;
            }
        }
    }
    newgc.crossings = newgc
        .crossings
        .iter()
        .copied()
        .filter(|v| v.abs() != tloop)
        .collect();
    newgc.crossings = renumber(newgc.crossings);
    newgc
}

/// Legacy operational splitting heuristic (planar branch; `planar` is always
/// true here). A positive result only identifies a syntactic/geometric split;
/// it does not certify that both induced factors are nontrivial. New
/// classification code should use `composite::certified_composite` instead.
pub fn is_composite(gc: &GaussCode, regionslist: &[Region]) -> bool {
    use std::collections::HashSet;
    let c = &gc.crossings;
    let n = c.len();

    // First test: a proper prefix closed under negation, disjoint from the rest.
    for i in 0..n {
        let a = &c[..i];
        let aset: HashSet<i32> = a.iter().copied().collect();
        let mut flag = true;
        for &x in a {
            if !aset.contains(&(-x)) {
                flag = false;
                break;
            }
        }
        if flag && !a.is_empty() {
            let bset: HashSet<i32> = c[i..].iter().copied().collect();
            if aset.is_disjoint(&bset) {
                return true;
            }
        }
    }

    // Second test: a contiguous block sharing no crossing with the rest.
    for i in 0..n {
        for j in (i + 1)..n {
            let a = &c[i..j];
            let b_len = i + (n - j);
            if !a.is_empty() && b_len != 0 {
                let aabs: HashSet<i32> = a.iter().map(|v| v.abs()).collect();
                let babs: HashSet<i32> = c[..i]
                    .iter()
                    .chain(c[j..].iter())
                    .map(|v| v.abs())
                    .collect();
                if aabs.is_disjoint(&babs) {
                    let blob_arcs: HashSet<i32> = ((i as i32 + 1)..=(j as i32)).collect();
                    let ends: HashSet<i32> = gc.endpoints.iter().copied().collect();
                    if ends.is_subset(&blob_arcs) {
                        return false;
                    } else {
                        let ii = i as i32;
                        let jj = j as i32;
                        for region in regionslist {
                            let has = |a: i32, b: i32| region.contains(&(a, b));
                            if (has(ii, 1) && !has(jj, 1)) || (has(ii, -1) && !has(jj, -1)) {
                                return false;
                            } else if (has(ii, -1) && !has(jj, -1)) || (has(ii, 1) && !has(jj, 1)) {
                                return false;
                            }
                        }
                        return true;
                    }
                }
            }
        }
    }
    false
}

/// Port of `compare_gc`: -1 if gc1>gc2, 0 if equal, 1 if gc1<gc2.
pub fn compare_gc(gc1: &GaussCode, gc2: &GaussCode) -> i32 {
    let comps1 = [&gc1.crossings, &gc1.signs, &gc1.endpoints];
    let comps2 = [&gc2.crossings, &gc2.signs, &gc2.endpoints];
    for n in 0..3 {
        let a = comps1[n];
        let b = comps2[n];
        if a.len() > b.len() {
            return -1;
        } else if a.len() < b.len() {
            return 1;
        }
        for i in 0..a.len() {
            if a[i].abs() > b[i].abs() {
                return -1;
            } else if a[i].abs() < b[i].abs() {
                return 1;
            }
            if a[i] > b[i] {
                return -1;
            } else if a[i] < b[i] {
                return 1;
            }
        }
    }
    0
}

use std::collections::HashSet;

/// Port of `remove_R2`. `remove` is an entry from `search_r2`
/// ([i, i+1, idx_i, idx_ip1]). `the_pd` is unused in the Python body, so omitted.
pub fn remove_r2(
    gc: &GaussCode,
    remove: &[i32; 4],
    the_regions: &[Region],
    out_region: &Region,
) -> GaussCode {
    let mut newgc = gc.clone();
    let outside_region: HashSet<(i32, i32)> = out_region.iter().copied().collect();
    let a1 = remove[1];
    let a2 = remove[2].max(remove[3]);
    let target: HashSet<i32> = [a1, a2].into_iter().collect();

    let mut r2: Vec<(i32, i32)> = the_regions
        .iter()
        .find(|region| region.iter().map(|m| m.0).collect::<HashSet<i32>>() == target)
        .expect("r2 region not found")
        .clone();
    if r2[0].0 > r2[1].0 {
        r2.swap(0, 1);
    }

    let aux: Vec<i32> = remove.iter().map(|&x| gc.crossings[x as usize]).collect();
    for k in &aux {
        if let Some(p) = newgc.crossings.iter().position(|v| v == k) {
            newgc.crossings.remove(p);
        }
    }

    let mn = *remove.iter().min().unwrap();
    let mx = if mn == 0 {
        0usize
    } else {
        let upto = (mn as usize).min(newgc.crossings.len());
        newgc.crossings[..upto]
            .iter()
            .map(|v| v.abs() as usize)
            .max()
            .unwrap_or(0)
    };
    let lo = mx.min(newgc.signs.len());
    let hi = (mx + 2).min(newgc.signs.len());
    let aux1: Vec<i32> = newgc.signs[..lo]
        .iter()
        .chain(newgc.signs[hi..].iter())
        .copied()
        .collect();
    newgc.crossings = renumber(newgc.crossings);
    newgc.signs = aux1;

    let arc0 = r2[0].0;
    let sgn0 = r2[0].1;
    if outside_region.contains(&(arc0 + 1, -sgn0)) || outside_region.contains(&(arc0 - 1, -sgn0)) {
        let reg_new = regions(&build_pd(&newgc));
        let mut aux_new: Region = Vec::new();
        for x in &reg_new {
            if x.contains(&(arc0 - 1, -sgn0)) {
                aux_new = x.clone();
                break;
            }
        }
        if aux_new.is_empty() {
            newgc.endpoints = vec![0];
        }
        if newgc.crossings.is_empty() && newgc.signs.is_empty() {
            newgc.endpoints = vec![0];
        } else {
            let mut finaux: Vec<i32> = Vec::new();
            for m in &aux_new {
                if !finaux.contains(&m.0) {
                    finaux.push(m.0);
                }
            }
            finaux.sort();
            newgc.endpoints = finaux;
        }
    } else {
        let mut aux = newgc.endpoints.clone();
        let m34 = remove[3].max(remove[2]);
        let mut toremove: Vec<usize> = Vec::new();
        for i in 0..aux.len() {
            if aux[i] < remove[1] {
                continue;
            } else if aux[i] == remove[1] {
                toremove.push(i);
            } else if aux[i] > remove[1] && aux[i] < m34 {
                aux[i] -= 2;
            } else if aux[i] == m34 {
                toremove.push(i);
            } else if aux[i] > m34 {
                aux[i] -= 4;
            }
        }
        for &i in toremove.iter().rev() {
            aux.remove(i);
        }
        let mut finaux: Vec<i32> = Vec::new();
        for &item in &aux {
            if !finaux.contains(&item) {
                finaux.push(item);
            }
        }
        finaux.sort();
        newgc.endpoints = finaux;
    }
    newgc
}

/// Port of `add_R1`. split_pos = (arc, orientation); sign in {-1,1}; over in {0,1}.
/// (The `split_pos[0] == max_arc` branch is a latent bug in the Python and is
/// never reached by valid callers; not replicated.)
pub fn add_r1(
    gc: &GaussCode,
    the_regions: &[Region],
    split_pos: (i32, i32),
    sign: i32,
    over: i32,
) -> GaussCode {
    let mut newgc = gc.clone();
    // No crossings (trivial diagram) -> no R1 site; return unchanged (no-op move).
    let max_cross = match newgc.crossings.iter().map(|v| v.abs()).max() {
        Some(m) => m,
        None => return newgc,
    };
    let max_arc = 2 * max_cross + 1;
    let sp = split_pos.0;
    let over_b = over != 0;

    let pair = if !over_b {
        [-(max_cross + 1), max_cross + 1]
    } else {
        [max_cross + 1, -(max_cross + 1)]
    };
    let mut new_cross: Vec<i32> = newgc.crossings[..sp as usize].to_vec();
    new_cross.extend_from_slice(&pair);
    new_cross.extend_from_slice(&newgc.crossings[sp as usize..]);

    let target_val = if !over_b {
        -(max_cross + 1)
    } else {
        max_cross + 1
    };
    let mx_ind = new_cross.iter().position(|&v| v == target_val).unwrap();
    let val = sign; // sign==1 -> +1, sign==-1 -> -1
    if mx_ind == 0 {
        newgc.signs.insert(0, val);
    } else {
        let prev = new_cross[..mx_ind].iter().map(|v| v.abs()).max().unwrap();
        let idx = (prev as usize).min(newgc.signs.len()); // Python list.insert clamps
        newgc.signs.insert(idx, val);
    }
    newgc.crossings = renumber(new_cross);

    let mut lst_arcs: Vec<i32> = (0..=sp).collect();
    lst_arcs.push(max_arc + 1);
    lst_arcs.push(max_arc + 2);
    lst_arcs.extend((sp + 1)..(2 * max_cross + 2));

    let mut new_arcs: Vec<i32> = Vec::new();
    if newgc.endpoints.contains(&sp) {
        let ends_set: HashSet<i32> = newgc.endpoints.iter().copied().collect();
        let mut outside_arc: Option<(i32, i32)> = None;
        let mut outside_arc_count = 0;
        for region in the_regions {
            let arcset: HashSet<i32> = region.iter().map(|m| m.0).collect();
            if ends_set == arcset {
                for m in region {
                    if m.0 == sp {
                        outside_arc_count += 1;
                        outside_arc = Some(*m);
                    }
                }
                break;
            }
        }
        // Invalid R1 split site (Python would sys.exit here) -> treat as no-op.
        let oa = match outside_arc {
            Some(o) => o,
            None => return gc.clone(),
        };
        let splindex = newgc.endpoints.iter().position(|&v| v == sp).unwrap();
        let make = |three: bool| -> Vec<i32> {
            let mut v: Vec<i32> = newgc.endpoints[..splindex].to_vec();
            if three {
                v.extend_from_slice(&[sp, sp + 1, sp + 2]);
            } else {
                v.extend_from_slice(&[sp, sp + 2]);
            }
            v.extend(newgc.endpoints[splindex + 1..].iter().map(|x| x + 2));
            v
        };
        let is_special = (sp == 0 && (split_pos.1 == -1 || split_pos.1 == 1))
            || (sp == max_arc - 1 && (split_pos.1 == -1 || split_pos.1 == 1))
            || outside_arc_count == 2;
        if is_special {
            new_arcs = make(true);
        } else if oa.1 == 1 {
            if (!over_b && sign == -1) || (over_b && sign == 1) {
                new_arcs = make(true);
            } else if (!over_b && sign == 1) || (over_b && sign == -1) {
                new_arcs = make(false);
            }
        } else if oa.1 == -1 {
            if (!over_b && sign == -1) || (over_b && sign == 1) {
                new_arcs = make(false);
            } else if (!over_b && sign == 1) || (over_b && sign == -1) {
                new_arcs = make(true);
            }
        }
    } else {
        for &arc in &newgc.endpoints {
            new_arcs.push(lst_arcs.iter().position(|&v| v == arc).unwrap() as i32);
        }
    }

    let mut auxarcs: Vec<i32> = Vec::new();
    for &item in &new_arcs {
        if !auxarcs.contains(&item) {
            auxarcs.push(item);
        }
    }
    auxarcs.sort();
    newgc.endpoints = auxarcs;
    newgc
}

/// Port of `find_R3`. Returns (crossings, triangle) = (valid_R3, regions_for_R3).
/// `flag` is a running counter that persists across regions (faithful to the
/// Python); index -1 uses Python's wrap to the last element.
pub fn find_r3(gc: &GaussCode, regs1: &[Region]) -> (Vec<Vec<[i32; 2]>>, Vec<Region>) {
    let n = gc.crossings.len() as i32;
    let gci = |idx: i32| -> i32 {
        if idx < 0 {
            gc.crossings[(idx + n) as usize]
        } else {
            gc.crossings[idx as usize]
        }
    };
    let ends_set: HashSet<i32> = gc.endpoints.iter().copied().collect();
    let mut crossings: Vec<Vec<[i32; 2]>> = Vec::new();
    let mut triangle: Vec<Region> = Vec::new();
    let mut flag = 0;
    for x0 in regs1 {
        if x0.len() == 3 {
            let arcset: HashSet<i32> = x0.iter().map(|m| m.0).collect();
            let c0 = gci(x0[0].0 - 1).abs();
            let c1 = gci(x0[1].0 - 1).abs();
            let c2 = gci(x0[2].0 - 1).abs();
            if arcset != ends_set && c0 != c1 && c1 != c2 && c2 != c0 {
                let mut x = x0.clone();
                x.sort_by_key(|m| m.0);
                let mut temp: Vec<[i32; 2]> = Vec::new();
                for i in 0..3 {
                    temp.push([gci(x[i].0 - 1), gci(x[i].0)]);
                }
                for j in 0..3 {
                    if temp[j][0].signum() == temp[j][1].signum() {
                        flag += 1;
                    }
                    if flag == 2 {
                        flag = 0;
                        crossings.push(temp.clone());
                        triangle.push(x.clone());
                    }
                }
            }
        }
    }
    (crossings, triangle)
}

/// Port of `apply_R3`. `where_` is a valid_R3 entry; `r3_region` the triangle.
pub fn apply_r3(
    gc: &GaussCode,
    where_: &[[i32; 2]],
    r3_region: &Region,
    the_regions: &[Region],
) -> GaussCode {
    let mut newgc = gc.clone();
    let after: Vec<[i32; 2]> = where_.iter().map(|p| [p[1], p[0]]).collect();

    let (a1, a2, a3) = (r3_region[0].0, r3_region[1].0, r3_region[2].0);
    let (s1, s2, s3) = (r3_region[0].1, r3_region[1].1, r3_region[2].1);

    let ends_set: HashSet<i32> = gc.endpoints.iter().copied().collect();
    let tri_set: HashSet<i32> = [a1, a2, a3].into_iter().collect();
    let mut outside_region: Option<&Region> = None;
    let mut r3reg: Option<&Region> = None;
    for region in the_regions {
        let arcset: HashSet<i32> = region.iter().map(|m| m.0).collect();
        if ends_set == arcset {
            outside_region = Some(region);
        }
        if tri_set == arcset {
            r3reg = Some(region);
        }
    }
    let outside_region = outside_region.expect("outside region not found");
    let r3reg = r3reg.expect("r3 region not found");

    let ro = [r3reg[0].0, r3reg[1].0, r3reg[2].0];
    let mut dir = 1;
    if [a3, a2, a1] == ro || [a2, a1, a3] == ro || [a1, a3, a2] == ro {
        dir = -1;
    }
    let sg = |v: i32| v.signum();
    let r1 = [(a2 + dir * sg(s2), -sg(s2)), (a3 - dir * sg(s3), -sg(s3))];
    let r2 = [(a3 + dir * sg(s3), -sg(s3)), (a1 - dir * sg(s1), -sg(s1))];
    let r3 = [(a1 + dir * sg(s1), -sg(s1)), (a2 - dir * sg(s2), -sg(s2))];

    // The Python "triangle == exterior" guard compares an int-set to a
    // tuple-set, so it is always false; omitted.
    let outset: HashSet<(i32, i32)> = outside_region.iter().copied().collect();
    let subset = |r: &[(i32, i32); 2]| r.iter().all(|t| outset.contains(t));
    let remove_first = |v: &mut Vec<i32>, val: i32| {
        if let Some(p) = v.iter().position(|&e| e == val) {
            v.remove(p);
        }
    };
    if subset(&r1) {
        newgc.endpoints.push(a1);
    }
    if !subset(&r1) && newgc.endpoints.contains(&a1) {
        remove_first(&mut newgc.endpoints, a1);
    }
    if subset(&r2) {
        newgc.endpoints.push(a2);
    }
    if !subset(&r2) && newgc.endpoints.contains(&a2) {
        remove_first(&mut newgc.endpoints, a2);
    }
    if subset(&r3) {
        newgc.endpoints.push(a3);
    }
    if !subset(&r3) && newgc.endpoints.contains(&a3) {
        remove_first(&mut newgc.endpoints, a3);
    }
    newgc.endpoints.sort();

    let mut perm1: Vec<i32> = Vec::new();
    for &x in &newgc.crossings {
        let a = x.abs();
        if !perm1.contains(&a) {
            perm1.push(a);
        }
    }
    for i in 0..newgc.crossings.len() {
        for j in 0..3 {
            if newgc.crossings[i] == where_[j][0] {
                newgc.crossings[i] = after[j][0];
            } else if newgc.crossings[i] == where_[j][1] {
                newgc.crossings[i] = after[j][1];
            }
        }
    }
    let mut perm2: Vec<i32> = Vec::new();
    for &y in &newgc.crossings {
        let a = y.abs();
        if !perm2.contains(&a) {
            perm2.push(a);
        }
    }
    let mut checked: Vec<i32> = Vec::new();
    for i in 0..perm1.len() {
        if !checked.contains(&perm1[i]) && perm1[i] != perm2[i] {
            newgc
                .signs
                .swap((perm1[i] - 1) as usize, (perm2[i] - 1) as usize);
            checked.push(perm1[i]);
            checked.push(perm2[i]);
        }
    }
    newgc.crossings = renumber(newgc.crossings);

    let mut auxsign: Vec<i32> = Vec::new();
    for &item in &newgc.endpoints {
        if !auxsign.contains(&item) {
            auxsign.push(item);
        }
    }
    auxsign.sort();
    newgc.endpoints = auxsign;
    newgc
}

// ---- add_R2 endpoint helpers (small_arc / great_arc / none_arc) ----
fn shift_arcs(mut aux: Vec<i32>, arc1: i32, arc2: i32) -> Vec<i32> {
    for v in aux.iter_mut() {
        if *v > arc1 && *v <= arc2 {
            *v += 2;
        } else if *v > arc2 {
            *v += 4;
        }
    }
    aux
}
fn small_arc(endpoints: &[i32], arc1: i32, arc2: i32) -> Vec<i32> {
    let mut aux = shift_arcs(endpoints.to_vec(), arc1, arc2);
    aux.push(arc1 + 2);
    aux.push(arc2 + 2 + 1);
    aux.sort();
    aux
}
fn great_arc(endpoints: &[i32], arc1: i32, arc2: i32) -> Vec<i32> {
    let mut aux = shift_arcs(endpoints.to_vec(), arc1, arc2);
    aux.push(arc1 + 1);
    aux.push(arc2 + 2 + 2);
    aux.sort();
    aux
}
fn none_arc(endpoints: &[i32], arc1: i32, arc2: i32) -> Vec<i32> {
    let mut aux = shift_arcs(endpoints.to_vec(), arc1, arc2);
    aux.sort();
    aux
}

/// Port of `add_R2`: add an R2 pair between (arc1,sign1) and (arc2,sign2).
/// over in {0,1}, region in {0,1}.
pub fn add_r2(
    gc: &GaussCode,
    out_reg: &Region,
    arc1_: i32,
    sign1_: i32,
    arc2_: i32,
    sign2_: i32,
    over: i32,
    region: i32,
) -> GaussCode {
    let mut newgc = gc.clone();
    let mut nor = out_reg.clone(); // newout_reg
    let (mut arc1, mut sign1, mut arc2, mut sign2) = (arc1_, sign1_, arc2_, sign2_);
    if arc2 < arc1 {
        std::mem::swap(&mut arc1, &mut arc2);
        std::mem::swap(&mut sign1, &mut sign2);
    }
    let max_cross = *newgc.crossings.iter().max().unwrap();
    let m = max_cross;
    let n = newgc.crossings.len();
    let insert_at = if arc1.min(arc2) == 0 {
        0usize
    } else {
        let upto = (arc1 as usize).min(n);
        newgc.crossings[..upto]
            .iter()
            .map(|v| v.abs() as usize)
            .max()
            .unwrap_or(0)
    };

    // --- crossing insertion ---
    let over_b = over != 0;
    let (mid1, mid2, ssa, ssb): (i32, i32, i32, i32);
    let (mid3, mid4): (i32, i32);
    if !over_b {
        mid1 = -(m + 1);
        mid2 = -(m + 2);
        if sign1 > 0 && sign2 > 0 {
            mid3 = m + 2;
            mid4 = m + 1;
            ssa = 1;
            ssb = -1;
        } else if sign1 < 0 && sign2 > 0 {
            mid3 = m + 1;
            mid4 = m + 2;
            ssa = 1;
            ssb = -1;
        } else if sign1 > 0 && sign2 < 0 {
            mid3 = m + 1;
            mid4 = m + 2;
            ssa = -1;
            ssb = 1;
        } else {
            mid3 = m + 2;
            mid4 = m + 1;
            ssa = -1;
            ssb = 1;
        }
    } else {
        mid1 = m + 1;
        mid2 = m + 2;
        if sign1 > 0 && sign2 > 0 {
            mid3 = -(m + 2);
            mid4 = -(m + 1);
            ssa = -1;
            ssb = 1;
        } else if sign1 > 0 && sign2 < 0 {
            mid3 = -(m + 1);
            mid4 = -(m + 2);
            ssa = 1;
            ssb = -1;
        } else if sign1 < 0 && sign2 < 0 {
            mid3 = -(m + 2);
            mid4 = -(m + 1);
            ssa = 1;
            ssb = -1;
        } else {
            mid3 = -(m + 1);
            mid4 = -(m + 2);
            ssa = -1;
            ssb = 1;
        }
    }
    let a1u = (arc1 as usize).min(newgc.crossings.len());
    let a2u = (arc2 as usize).min(newgc.crossings.len());
    let mut nc: Vec<i32> = newgc.crossings[..a1u].to_vec();
    nc.push(mid1);
    nc.push(mid2);
    nc.extend_from_slice(&newgc.crossings[a1u..a2u]);
    nc.push(mid3);
    nc.push(mid4);
    nc.extend_from_slice(&newgc.crossings[a2u..]);
    let ins = insert_at.min(newgc.signs.len());
    let mut ns: Vec<i32> = newgc.signs[..ins].to_vec();
    ns.push(ssa);
    ns.push(ssb);
    ns.extend_from_slice(&newgc.signs[ins..]);
    newgc.crossings = renumber(nc);
    newgc.signs = ns;

    // --- endpoint / region bookkeeping ---
    let to_arcs = |v: &[(i32, i32)]| -> Vec<i32> { v.iter().map(|t| t.0).collect() };
    let idx = |v: &[(i32, i32)], t: (i32, i32)| v.iter().position(|&x| x == t).unwrap();
    let has = |v: &[(i32, i32)], t: (i32, i32)| v.contains(&t);

    let in_p1 = has(&nor, (arc1, sign1));
    let in_m1 = has(&nor, (arc1, -sign1));
    let in_p2 = has(&nor, (arc2, sign2));
    let in_m2 = has(&nor, (arc2, -sign2));
    let in_a2s1 = has(&nor, (arc2, sign1));
    let in_a2m1 = has(&nor, (arc2, -sign1));

    let slc = |v: &[(i32, i32)], a: usize, b: usize| -> Vec<(i32, i32)> {
        let len = v.len();
        v[a.min(len)..b.min(len)].to_vec()
    };
    let tail = |v: &[(i32, i32)], a: usize| -> Vec<(i32, i32)> {
        let len = v.len();
        v[a.min(len)..].to_vec()
    };

    let aux: Vec<i32>;

    if arc1 == 0 && arc2 == 2 * max_cross && in_p1 && in_p2 && in_m1 && in_m2 {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if *t == (arc1, -sign1) {
                *t = (arc1 + 2, -sign1);
            } else if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let mut at: Vec<(i32, i32)> = Vec::new();
        let cut1;
        if sign1 > 0 {
            cut1 = a1i + 1;
            if a1i < a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
        } else {
            cut1 = a1i;
            if a1i < a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
        }
        let cut2;
        if sign2 > 0 {
            cut2 = a2i + 1;
            if a1i < a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
        } else {
            cut2 = a2i;
            if a1i < a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
        }
        let (cut1, cut2) = if cut1 > cut2 {
            (cut2, cut1)
        } else {
            (cut1, cut2)
        };
        if a1i < a2i {
            if sign1 > 0 && sign2 > 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([
                        (arc1 + 1, sign1),
                        (arc1 + 2, sign1),
                        (arc2 + 3, sign2),
                        (arc2 + 2, sign2),
                    ]);
                }
            } else if sign1 > 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 2, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                }
            } else if sign1 < 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([
                        (arc1 + 1, sign1),
                        (arc1 + 2, sign1),
                        (arc2 + 3, sign2),
                        (arc2 + 2, sign2),
                    ]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 2, sign2)]);
                }
            }
        } else {
            if sign1 > 0 && sign2 > 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else if sign1 > 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                }
            } else if sign1 < 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                }
            } else {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                }
            }
        }
        aux = to_arcs(&at);
    } else if (arc1 == arc2 && arc1 == 0 && in_p1 && in_p2)
        || (arc1 == arc2 && arc1 == 2 * max_cross && in_p1 && in_p2)
    {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let cut1 = if sign1 > 0 { a1i + 1 } else { a1i };
        let cut2 = if sign2 > 0 { a2i + 1 } else { a2i };
        let mut at: Vec<(i32, i32)> = Vec::new();
        let seed_a = [
            (arc1 + 4, -sign1),
            (arc1 + 4, sign1),
            (arc1 + 1, -sign1),
            (arc1 + 2, sign1),
        ];
        let seed_b = [(arc1 + 2, sign1), (arc2 + 3, sign2)];
        if arc1 == 0 {
            if cut1 != cut2 {
                if a1i < a2i {
                    if region == 0 {
                        at.extend(seed_a);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    } else {
                        at.extend(seed_b);
                        at.extend(slc(&nor, cut1, cut2));
                    }
                } else {
                    if region == 0 {
                        at.extend(seed_b);
                        at.extend(slc(&nor, cut1, cut2));
                    } else {
                        at.extend(seed_a);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    }
                }
            } else {
                if a1i < a2i {
                    if region == 0 {
                        at.extend(seed_b);
                        at.extend(slc(&nor, cut1, cut2));
                    } else {
                        at.extend(seed_a);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    }
                } else {
                    if region == 0 {
                        at.extend(seed_a);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    } else {
                        at.extend(seed_b);
                        at.extend(slc(&nor, cut1, cut2));
                    }
                }
            }
        } else {
            // arc1 == 2*max_cross
            if cut1 == cut2 {
                if a1i < a2i {
                    if region == 0 {
                        at.extend(seed_a);
                    } else {
                        at.extend(seed_b);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    }
                } else {
                    if region == 0 {
                        at.extend(seed_b);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    } else {
                        at.extend(seed_a);
                    }
                }
            } else {
                if a1i < a2i {
                    if region == 0 {
                        at.extend(seed_b);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    } else {
                        at.extend(seed_a);
                        at.extend(slc(&nor, cut1, cut2));
                    }
                } else {
                    if region == 0 {
                        at.extend(seed_a);
                        at.extend(slc(&nor, cut1, cut2));
                    } else {
                        at.extend(seed_b);
                        at.extend(slc(&nor, 0, cut1));
                        at.extend(tail(&nor, cut2));
                    }
                }
            }
        }
        aux = to_arcs(&at);
    } else if arc1 == arc2 && in_p1 && in_p2 {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let cut1 = if sign1 > 0 { a1i + 1 } else { a1i };
        let cut2 = if sign2 > 0 { a2i + 1 } else { a2i };
        let mut at: Vec<(i32, i32)> = Vec::new();
        let seed_a = [
            (arc1 + 4, -sign1),
            (arc1 + 4, sign1),
            (arc1 + 1, -sign1),
            (arc1 + 2, sign1),
        ];
        let seed_b = [(arc1 + 2, sign1), (arc2 + 3, sign2)];
        if cut1 == cut2 {
            if a1i < a2i {
                if region == 0 {
                    at.extend(seed_a);
                } else {
                    at.extend(seed_b);
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else {
                if region == 0 {
                    at.extend(seed_b);
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                } else {
                    at.extend(seed_a);
                }
            }
        } else {
            if a1i < a2i {
                if region == 0 {
                    at.extend(seed_b);
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                } else {
                    at.extend(seed_a);
                    at.extend(slc(&nor, cut1, cut2));
                }
            } else {
                if region == 0 {
                    at.extend(seed_a);
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(seed_b);
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            }
        }
        aux = to_arcs(&at);
    } else if (arc1 == 0 && arc1 != arc2 && in_p1 && in_p2 && in_m1 && in_m2)
        || (arc2 == 2 * max_cross && arc1 != arc2 && in_p1 && in_p2 && in_m1 && in_m2)
    {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if *t == (arc1, -sign1) {
                *t = (arc1 + 2, -sign1);
            } else if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let mut at: Vec<(i32, i32)> = Vec::new();
        let cut1;
        if sign1 > 0 {
            cut1 = a1i + 1;
            if a1i < a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
        } else {
            cut1 = a1i;
            if a1i < a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
        }
        let cut2;
        if sign2 > 0 {
            cut2 = a2i + 1;
            if a1i < a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
        } else {
            cut2 = a2i;
            if a1i < a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
        }
        let (cut1, cut2) = if cut1 > cut2 {
            (cut2, cut1)
        } else {
            (cut1, cut2)
        };
        if a1i < a2i {
            if sign1 > 0 && sign2 > 0 {
                if region == 1 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                }
            } else if sign1 > 0 && sign2 < 0 {
                if region == 1 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                }
            } else if sign1 < 0 && sign2 < 0 {
                if region == 1 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                }
            } else {
                if region == 1 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                }
            }
        } else {
            if sign1 > 0 && sign2 > 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else if sign1 > 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                }
            } else if sign1 < 0 && sign2 < 0 {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
                }
            } else {
                if region == 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc2 + 3, sign2)]);
                }
            }
        }
        aux = to_arcs(&at);
    } else if in_p1 && in_m1 && in_p2 && !in_m2 {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let mut at: Vec<(i32, i32)> = Vec::new();
        let cut1;
        if sign1 > 0 {
            cut1 = a1i + 1;
            if a1i < a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
        } else {
            cut1 = a1i;
            if a1i < a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
        }
        let cut2;
        if sign2 > 0 {
            cut2 = a2i + 1;
            if a1i < a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
        } else {
            cut2 = a2i;
            if a1i < a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
        }
        let (cut1, cut2) = if cut1 > cut2 {
            (cut2, cut1)
        } else {
            (cut1, cut2)
        };
        if region == 1 {
            if a1i < a2i {
                if sign1 > 0 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else {
                if sign1 > 0 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                }
            }
        } else {
            if a1i < a2i {
                if sign1 < 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                }
            } else {
                if sign1 < 0 {
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 2, sign1), (arc2 + 3, sign2)]);
                }
            }
        }
        aux = to_arcs(&at);
    } else if in_a2s1 && in_a2m1 && in_p1 && !in_m1 {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let mut at: Vec<(i32, i32)> = Vec::new();
        let cut1;
        if sign1 > 0 {
            cut1 = a1i + 1;
            if a1i < a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
        } else {
            cut1 = a1i;
            if a1i < a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
        }
        let cut2;
        if sign2 > 0 {
            cut2 = a2i + 1;
            if a1i < a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
        } else {
            cut2 = a2i;
            if a1i < a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 1 {
                at.push((arc2 + 4, sign1));
            } // faithful: sign1 here (Python quirk)
        }
        let (cut1, cut2) = if cut1 > cut2 {
            (cut2, cut1)
        } else {
            (cut1, cut2)
        };
        if region == 1 {
            if a1i < a2i {
                if sign2 > 0 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 4, sign2)]);
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                }
            } else {
                if sign2 > 0 {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                } else {
                    at.extend(slc(&nor, 0, cut1));
                    at.extend(tail(&nor, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 4, sign2)]);
                }
            }
        } else {
            if a1i < a2i {
                if sign2 < 0 {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 4, sign2)]);
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                }
            } else {
                if sign2 < 0 {
                    at.extend(slc(&nor, cut1, cut2));
                } else {
                    at.extend(slc(&nor, cut1, cut2));
                    at.extend([(arc1 + 1, sign1), (arc2 + 4, sign2)]);
                }
            }
        }
        aux = to_arcs(&at);
    } else if in_p1 && in_p2 && in_m1 && in_m2 {
        let a1i = idx(&nor, (arc1, sign1));
        let a2i = idx(&nor, (arc2, sign2));
        for t in nor.iter_mut() {
            if *t == (arc1, -sign1) {
                *t = (arc1 + 2, -sign1);
            } else if t.0 > arc1 && t.0 <= arc2 {
                *t = (t.0 + 2, t.1);
            } else if t.0 > arc2 {
                *t = (t.0 + 4, t.1);
            }
        }
        let mut at: Vec<(i32, i32)> = Vec::new();
        let cut1;
        if sign1 > 0 {
            cut1 = a1i + 1;
            if a1i < a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
        } else {
            cut1 = a1i;
            if a1i < a2i && region == 1 {
                at.push((arc1 + 2, sign1));
            }
            if a1i > a2i && region == 0 {
                at.push((arc1 + 2, sign1));
            }
        }
        let cut2;
        if sign2 > 0 {
            cut2 = a2i + 1;
            if a1i < a2i && region == 1 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
        } else {
            cut2 = a2i;
            if a1i < a2i && region == 0 {
                at.push((arc2 + 4, sign2));
            }
            if a1i > a2i && region == 1 {
                at.push((arc2 + 4, sign1));
            } // faithful: sign1 (Python quirk)
        }
        let (cut1, cut2) = if cut1 > cut2 {
            (cut2, cut1)
        } else {
            (cut1, cut2)
        };
        if sign1 > 0 && sign2 > 0 {
            if region == 1 {
                at.extend(slc(&nor, 0, cut1));
                at.extend(tail(&nor, cut2));
                at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
            } else {
                at.extend(slc(&nor, cut1, cut2));
            }
        }
        if sign1 > 0 && sign2 < 0 {
            if region == 1 {
                at.extend(slc(&nor, 0, cut1));
                at.extend(tail(&nor, cut2));
                at.extend([(arc2 + 3, sign2)]);
            } else {
                at.extend(slc(&nor, cut1, cut2));
                at.extend([(arc1 + 1, sign1)]);
            }
        }
        if sign1 < 0 && sign2 < 0 {
            if region == 1 {
                at.extend(slc(&nor, 0, cut1));
                at.extend(tail(&nor, cut2));
                at.extend([(arc1 + 1, sign1), (arc2 + 3, sign2)]);
            } else {
                at.extend(slc(&nor, cut1, cut2));
            }
        }
        if sign1 < 0 && sign2 > 0 {
            if region == 1 {
                at.extend(slc(&nor, 0, cut1));
                at.extend(tail(&nor, cut2));
                at.extend([(arc2 + 3, sign2)]);
            } else {
                at.extend(slc(&nor, cut1, cut2));
                at.extend([(arc1 + 1, sign1)]);
            }
        }
        // dedup tuples, then map to arcs, then sort
        let mut aux_sec: Vec<(i32, i32)> = Vec::new();
        for &item in &at {
            if !aux_sec.contains(&item) {
                aux_sec.push(item);
            }
        }
        let mut a2: Vec<i32> = aux_sec.iter().map(|m| m.0).collect();
        a2.sort();
        aux = a2;
    } else if in_p1 && in_p2 {
        if arc1 == arc2 && sign1 == sign2 && nor.len() == 1 {
            aux = if region == 0 {
                vec![arc1 + 2]
            } else {
                vec![arc1, arc1 + 4]
            };
        } else {
            let a1i = idx(&nor, (arc1, sign1));
            let a2i = idx(&nor, (arc2, sign2));
            for t in nor.iter_mut() {
                if t.0 > arc1 && t.0 <= arc2 {
                    *t = (t.0 + 2, t.1);
                } else if t.0 > arc2 {
                    *t = (t.0 + 4, t.1);
                }
            }
            let mut at: Vec<(i32, i32)> = Vec::new();
            let cut1;
            if sign1 > 0 {
                cut1 = a1i + 1;
                if a1i < a2i && region == 0 {
                    at.push((arc1 + 2, sign1));
                }
                if a1i > a2i && region == 1 {
                    at.push((arc1 + 2, sign1));
                }
            } else {
                cut1 = a1i;
                if a1i < a2i && region == 1 {
                    at.push((arc1 + 2, sign1));
                }
                if a1i > a2i && region == 0 {
                    at.push((arc1 + 2, sign1));
                }
            }
            let cut2;
            if sign2 > 0 {
                cut2 = a2i + 1;
                if a1i < a2i && region == 1 {
                    at.push((arc2 + 4, sign2));
                }
                if a1i > a2i && region == 0 {
                    at.push((arc2 + 4, sign2));
                }
            } else {
                cut2 = a2i;
                if a1i < a2i && region == 0 {
                    at.push((arc2 + 4, sign2));
                }
                if a1i > a2i && region == 1 {
                    at.push((arc2 + 4, sign2));
                }
            }
            let (cut1, cut2) = if cut1 > cut2 {
                (cut2, cut1)
            } else {
                (cut1, cut2)
            };
            if region == 1 {
                at.extend(slc(&nor, 0, cut1));
                at.extend(tail(&nor, cut2));
            } else {
                at.extend(slc(&nor, cut1, cut2));
            }
            aux = to_arcs(&at);
        }
    } else if in_m1 && in_m2 {
        let mut temp_out: Vec<i32> = nor.iter().map(|m| m.0).collect();
        temp_out.sort();
        let mut temp_out = shift_arcs(temp_out, arc1, arc2);
        temp_out.extend([arc1 + 1, arc1 + 2, arc2 + 3, arc2 + 4]);
        let mut aux_sec: Vec<i32> = Vec::new();
        for &item in &temp_out {
            if !aux_sec.contains(&item) {
                aux_sec.push(item);
            }
        }
        aux_sec.sort();
        aux = aux_sec;
    } else if newgc.endpoints.contains(&arc1) {
        aux = small_arc(&newgc.endpoints, arc1, arc2);
    } else if newgc.endpoints.contains(&arc2) {
        aux = great_arc(&newgc.endpoints, arc1, arc2);
    } else {
        aux = none_arc(&newgc.endpoints, arc1, arc2);
    }

    let mut auxsign: Vec<i32> = Vec::new();
    for &item in &aux {
        if !auxsign.contains(&item) {
            auxsign.push(item);
        }
    }
    auxsign.sort();
    newgc.endpoints = auxsign;
    newgc
}

// ============================================================
// Phase 4: stochastic search (is_prime)
// ============================================================

/// Minimal self-contained PRNG (xorshift64*) so builds stay dependency-free.
/// A fixed seed and identical search settings reproduce the same sampled moves.
/// Different seeds may leave different unresolved candidates at a finite budget.
pub struct Rng {
    state: u64,
}
impl Rng {
    pub fn new(seed: u64) -> Self {
        Rng {
            state: seed
                .wrapping_mul(2862933555777941757)
                .wrapping_add(3037000493)
                | 1,
        }
    }
    fn next_u64(&mut self) -> u64 {
        let mut x = self.state;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.state = x;
        x.wrapping_mul(0x2545F4914F6CDD1D)
    }
    /// Uniform float in [0, 1).
    pub fn rand(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 / (1u64 << 53) as f64
    }
    /// Uniform index in 0..n.
    pub fn choice(&mut self, n: usize) -> usize {
        (self.next_u64() % n as u64) as usize
    }
}

/// Dedup'd collection of Gauss codes (port of `searchtree`).
pub struct SearchTree {
    items: Vec<GaussCode>,
    seen: HashSet<String>,
}
impl SearchTree {
    pub fn new() -> Self {
        SearchTree {
            items: Vec::new(),
            seen: HashSet::new(),
        }
    }
    /// Add if new; return true if added (Python returns 1/0).
    pub fn create(&mut self, gc: GaussCode) -> bool {
        let k = gc.format();
        if self.seen.contains(&k) {
            return false;
        }
        self.seen.insert(k);
        self.items.push(gc);
        true
    }
    pub fn len(&self) -> usize {
        self.items.len()
    }
    pub fn is_empty(&self) -> bool {
        self.items.is_empty()
    }
    pub fn items(&self) -> &[GaussCode] {
        &self.items
    }
    /// compare_gc-minimum element.
    pub fn get_min(&self) -> Option<GaussCode> {
        self.items
            .iter()
            .min_by(|a, b| match compare_gc(a, b) {
                1 => std::cmp::Ordering::Less,     // a < b
                -1 => std::cmp::Ordering::Greater, // a > b
                _ => std::cmp::Ordering::Equal,
            })
            .cloned()
    }
}

impl Default for SearchTree {
    fn default() -> Self {
        Self::new()
    }
}

fn r2_combos(the_regions: &[Region]) -> Vec<((i32, i32), (i32, i32))> {
    let mut combos = Vec::new();
    for x in the_regions {
        for i in 0..x.len() {
            for j in (i + 1)..x.len() {
                if x[i].0 != x[j].0 || x[i].1 != x[j].1 {
                    combos.push((x[i], x[j]));
                }
            }
        }
    }
    combos
}

fn tree_remove_r1(gc: &GaussCode, valid_r1: &[i32], rng: &mut Rng) -> GaussCode {
    let loop_label = valid_r1[rng.choice(valid_r1.len())];
    remove_r1(gc, loop_label)
}
fn tree_add_r1(
    gc: &GaussCode,
    the_regions: &[Region],
    the_arcs: &[i32],
    rng: &mut Rng,
) -> GaussCode {
    let arc = the_arcs[rng.choice(the_arcs.len())];
    let sign = [-1, 1][rng.choice(2)];
    let over = [0, 1][rng.choice(2)];
    add_r1(gc, the_regions, (arc, 1), sign, over)
}
fn tree_remove_r2(
    gc: &GaussCode,
    valid_r2: &[[i32; 4]],
    the_regions: &[Region],
    out_reg: &Region,
    rng: &mut Rng,
) -> GaussCode {
    let x = valid_r2[rng.choice(valid_r2.len())];
    remove_r2(gc, &x, the_regions, out_reg)
}
fn tree_add_r2(
    gc: &GaussCode,
    out_reg: &Region,
    combos: &[((i32, i32), (i32, i32))],
    rng: &mut Rng,
) -> GaussCode {
    let (c0, c1) = combos[rng.choice(combos.len())];
    let over = [0, 1][rng.choice(2)];
    let region = [0, 1][rng.choice(2)];
    add_r2(gc, out_reg, c0.0, c0.1, c1.0, c1.1, over, region)
}
fn tree_apply_r3(
    gc: &GaussCode,
    valid_r3: &[Vec<[i32; 2]>],
    regions_for_r3: &[Region],
    the_regions: &[Region],
    rng: &mut Rng,
) -> GaussCode {
    let i = rng.choice(valid_r3.len());
    apply_r3(gc, &valid_r3[i], &regions_for_r3[i], the_regions)
}

/// Return an actual smaller diagram among the permitted symmetry images.
fn reducing_target(cand: &GaussCode, orig: &GaussCode, involution: bool) -> Option<GaussCode> {
    let mut images = vec![
        cand.clone(),
        mirror(cand),
        reverse_direction(cand),
        reverse_direction(&mirror(cand)),
    ];
    if involution {
        let sym = change_sign(cand);
        let mirsym = mir_sym(cand);
        images.extend([
            sym.clone(),
            reverse_direction(&sym),
            mirsym.clone(),
            reverse_direction(&mirsym),
        ]);
    }
    images.into_iter().find(|g| compare_gc(g, orig) == 1)
}

/// Search outcomes concern reductions, never mathematical primeness.
#[derive(Clone, Debug)]
pub enum SearchOutcome {
    Reduced { target: GaussCode },
    RandomBudgetExhausted,
    BoundedGraphExhausted,
    NodeBudgetExceeded,
    TimeBudgetExceeded,
}

#[derive(Clone, Debug)]
pub struct SearchResult {
    pub outcome: SearchOutcome,
    pub nodes: usize,
}

fn timed_out(deadline: Option<std::time::Instant>) -> bool {
    deadline
        .map(|d| std::time::Instant::now() >= d)
        .unwrap_or(false)
}

/// Random move sampling followed by finite remove-only descent.
/// The cap counts crossings, not visits. A cap below the input size is raised
/// to the input size; the CLI rejects that configuration instead.
pub fn search_random(
    gc: &GaussCode,
    maxcrossings: usize,
    maxdepth: usize,
    rng: &mut Rng,
    involution: bool,
    deadline: Option<std::time::Instant>,
) -> SearchResult {
    let mut nodes = 0;
    if timed_out(deadline) {
        return SearchResult {
            outcome: SearchOutcome::TimeBudgetExceeded,
            nodes,
        };
    }
    if let Some(target) = reducing_target(gc, gc, involution) {
        return SearchResult {
            outcome: SearchOutcome::Reduced { target },
            nodes,
        };
    }
    let cap = maxcrossings.max(gc.crossings.len() / 2);
    let mut current = gc.clone();
    for _ in 0..maxdepth {
        if timed_out(deadline) {
            return SearchResult {
                outcome: SearchOutcome::TimeBudgetExceeded,
                nodes,
            };
        }
        let regs = regions(&build_pd(&current));
        let out = sign_outside(&current, &regs);
        let v1 = search_r1(&current, &regs);
        let v2 = search_r2(&current, &v1, &regs);
        let (v3, r3) = find_r3(&current, &regs);
        let n = current.crossings.len() / 2;
        let combos = if n + 2 <= cap {
            r2_combos(&regs)
        } else {
            Vec::new()
        };
        // Preserve the legacy move-family weights, without constructing all
        // possible added diagrams just to sample one of them.
        let weights = [
            if n < cap { 0.2 } else { 0.0 },
            if !v1.is_empty() { 0.25 } else { 0.0 },
            if !v2.is_empty() { 0.25 } else { 0.0 },
            if !combos.is_empty() { 0.2 } else { 0.0 },
            if !v3.is_empty() { 0.25 } else { 0.0 },
        ];
        let total: f64 = weights.iter().sum();
        if total == 0.0 {
            break;
        }
        let mut draw = rng.rand() * total;
        let mut choice = weights.iter().rposition(|w| *w > 0.0).unwrap();
        for (i, weight) in weights.iter().enumerate() {
            if draw < *weight {
                choice = i;
                break;
            }
            draw -= weight;
        }
        current = match choice {
            0 => {
                let arcs: Vec<i32> = (0..(current.crossings.len() + 1) as i32).collect();
                tree_add_r1(&current, &regs, &arcs, rng)
            }
            1 => tree_remove_r1(&current, &v1, rng),
            2 => tree_remove_r2(&current, &v2, &regs, &out, rng),
            3 => tree_add_r2(&current, &out, &combos, rng),
            _ => tree_apply_r3(&current, &v3, &r3, &regs, rng),
        };
        nodes += 1;
        debug_assert!(current.crossings.len() / 2 <= cap);
        if let Some(target) = reducing_target(&current, gc, involution) {
            return SearchResult {
                outcome: SearchOutcome::Reduced { target },
                nodes,
            };
        }
    }
    // Every step strictly decreases crossings, so this phase is finite.
    loop {
        if timed_out(deadline) {
            return SearchResult {
                outcome: SearchOutcome::TimeBudgetExceeded,
                nodes,
            };
        }
        let regs = regions(&build_pd(&current));
        let out = sign_outside(&current, &regs);
        let v1 = search_r1(&current, &regs);
        let v2 = search_r2(&current, &v1, &regs);
        if v1.is_empty() && v2.is_empty() {
            break;
        }
        current = if !v1.is_empty() && (v2.is_empty() || rng.choice(2) == 0) {
            tree_remove_r1(&current, &v1, rng)
        } else {
            tree_remove_r2(&current, &v2, &regs, &out, rng)
        };
        nodes += 1;
        if let Some(target) = reducing_target(&current, gc, involution) {
            return SearchResult {
                outcome: SearchOutcome::Reduced { target },
                nodes,
            };
        }
    }
    SearchResult {
        outcome: SearchOutcome::RandomBudgetExhausted,
        nodes,
    }
}

/// Compatibility only: true means no reduction was found, not prime.
pub fn is_prime(
    gc: &GaussCode,
    maxcrossings: i32,
    maxdepth: i32,
    rng: &mut Rng,
    involution: bool,
) -> bool {
    !matches!(
        search_random(
            gc,
            maxcrossings.max(0) as usize,
            maxdepth.max(0) as usize,
            rng,
            involution,
            None
        )
        .outcome,
        SearchOutcome::Reduced { .. }
    )
}

/// Exhaust the move graph restricted to input crossings + max_extra unless a
/// reduction, node budget, or deadline stops the search first. Even complete
/// exhaustion of this bounded graph says nothing about paths above the cap.
pub fn search_deterministic(
    gc: &GaussCode,
    max_extra: usize,
    max_nodes: usize,
    involution: bool,
    deadline: Option<std::time::Instant>,
) -> SearchResult {
    let mut nodes = 0;
    if timed_out(deadline) {
        return SearchResult {
            outcome: SearchOutcome::TimeBudgetExceeded,
            nodes,
        };
    }
    if let Some(target) = reducing_target(gc, gc, involution) {
        return SearchResult {
            outcome: SearchOutcome::Reduced { target },
            nodes,
        };
    }
    let cap = (gc.crossings.len() / 2).saturating_add(max_extra);
    let mut seen: FxHashSet<GaussCode> = FxHashSet::default();
    let mut queue = std::collections::VecDeque::new();
    queue.push_back(gc.clone());
    seen.insert(gc.clone());
    while let Some(g) = queue.pop_front() {
        if timed_out(deadline) {
            return SearchResult {
                outcome: SearchOutcome::TimeBudgetExceeded,
                nodes,
            };
        }
        if nodes >= max_nodes {
            return SearchResult {
                outcome: SearchOutcome::NodeBudgetExceeded,
                nodes,
            };
        }
        nodes += 1;
        let regs = regions(&build_pd(&g));
        let out = sign_outside(&g, &regs);
        let v1 = search_r1(&g, &regs);
        let v2 = search_r2(&g, &v1, &regs);
        let mut neighbors = Vec::new();
        for x in v1 {
            neighbors.push(remove_r1(&g, x));
        }
        for x in &v2 {
            neighbors.push(remove_r2(&g, x, &regs, &out));
        }
        let (v3, r3) = find_r3(&g, &regs);
        for i in 0..v3.len() {
            neighbors.push(apply_r3(&g, &v3[i], &r3[i], &regs));
        }
        let n = g.crossings.len() / 2;
        if n < cap {
            for a in 0..(g.crossings.len() + 1) as i32 {
                if timed_out(deadline) {
                    return SearchResult {
                        outcome: SearchOutcome::TimeBudgetExceeded,
                        nodes,
                    };
                }
                for s in [-1, 1] {
                    for o in [0, 1] {
                        neighbors.push(add_r1(&g, &regs, (a, 1), s, o));
                    }
                }
            }
        }
        if n.saturating_add(2) <= cap {
            for (a, b) in r2_combos(&regs) {
                if timed_out(deadline) {
                    return SearchResult {
                        outcome: SearchOutcome::TimeBudgetExceeded,
                        nodes,
                    };
                }
                for o in [0, 1] {
                    for r in [0, 1] {
                        neighbors.push(add_r2(&g, &out, a.0, a.1, b.0, b.1, o, r));
                    }
                }
            }
        }
        for ng in neighbors {
            if timed_out(deadline) {
                return SearchResult {
                    outcome: SearchOutcome::TimeBudgetExceeded,
                    nodes,
                };
            }
            if ng.crossings.len() / 2 > cap {
                continue;
            }
            if let Some(target) = reducing_target(&ng, gc, involution) {
                return SearchResult {
                    outcome: SearchOutcome::Reduced { target },
                    nodes,
                };
            }
            if seen.insert(ng.clone()) {
                queue.push_back(ng);
            }
        }
    }
    SearchResult {
        outcome: SearchOutcome::BoundedGraphExhausted,
        nodes,
    }
}

/// Compatibility only: true means no reduction was found within the bounds.
pub fn is_prime_det(gc: &GaussCode, max_extra: usize, max_nodes: usize, involution: bool) -> bool {
    !matches!(
        search_deterministic(gc, max_extra, max_nodes, involution, None).outcome,
        SearchOutcome::Reduced { .. }
    )
}
