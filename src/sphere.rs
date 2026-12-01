//! Spherical knotoid operations.
//!
//! `GaussCode::endpoints` is retained as a deterministic auxiliary choice of
//! face for the legacy planar-map move constructors. It is not part of the
//! spherical diagram: every public entry point canonicalizes it from the face
//! incident to arc 0, and spherical equality compares only crossings/signs.

use crate::{
    add_r1, add_r2, apply_r3, build_pd, change_sign, find_r3, mir_sym, mirror, regions,
    remove_r1 as planar_remove_r1, remove_r2 as planar_remove_r2, reverse_direction,
    search_r2 as planar_search_r2, GaussCode, Region, Rng, SearchOutcome, SearchResult,
};
use rustc_hash::FxHashSet;
use std::collections::{HashMap, VecDeque};
use std::time::Instant;

/// Canonicalize crossing labels/signs and choose a stable auxiliary face.
/// The supplied endpoint vector is ignored, so any puncture choice yields the
/// same spherical code. Crossing labels are renumbered by first appearance,
/// with signs transported by the same old-label map.
pub fn canonical(gc: &GaussCode) -> GaussCode {
    validate(gc).expect("sphere::canonical requires a validated spherical Gauss code");
    let mut label_map = HashMap::<i32, i32>::new();
    let mut signs = Vec::new();
    let mut crossings = Vec::with_capacity(gc.crossings.len());
    for &visit in &gc.crossings {
        let old = visit.abs();
        let new = if let Some(&new) = label_map.get(&old) {
            new
        } else {
            let new = label_map.len() as i32 + 1;
            label_map.insert(old, new);
            signs.push(gc.signs[old as usize - 1]);
            new
        };
        crossings.push(if visit < 0 { -new } else { new });
    }
    if crossings.is_empty() {
        return GaussCode {
            crossings,
            signs,
            endpoints: vec![0],
        };
    }
    let normalized = GaussCode {
        crossings,
        signs,
        endpoints: vec![],
    };
    let regs = regions(&build_pd(&normalized));
    let tail = regs
        .iter()
        .filter(|r| r.iter().any(|(arc, _)| *arc == 0))
        .map(|r| {
            let mut arcs = r.iter().map(|x| x.0).collect::<Vec<_>>();
            arcs.sort_unstable();
            arcs.dedup();
            arcs
        })
        .min();
    let endpoints = tail.expect("validated code has one tail region containing arc 0");
    GaussCode {
        endpoints,
        ..normalized
    }
}

/// Validate crossing data and the sphere embedding. The auxiliary endpoint
/// vector is intentionally ignored.
pub fn validate(gc: &GaussCode) -> Result<(), String> {
    let n = gc.signs.len();
    if gc.crossings.len() != 2 * n {
        return Err("crossing visits and signs disagree".into());
    }
    if gc.signs.iter().any(|s| !matches!(*s, -1 | 1)) {
        return Err("crossing signs must be +/-1".into());
    }
    let mut seen = vec![[false; 2]; n + 1];
    for &visit in &gc.crossings {
        if visit == i32::MIN {
            return Err("crossing label is out of range".into());
        }
        let label = visit.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(visit > 0)] {
            return Err("each crossing must occur once over and once under".into());
        }
        seen[label][usize::from(visit > 0)] = true;
    }
    if seen.iter().skip(1).any(|v| !v[0] || !v[1]) {
        return Err("crossing labels must be contiguous and paired".into());
    }
    if n == 0 {
        return Ok(());
    }
    let regs = regions(&build_pd(gc));
    if regs.len() != n + 1 {
        return Err(format!(
            "non-spherical Gauss code: expected {} regions, found {}",
            n + 1,
            regs.len()
        ));
    }
    let tails = regs.iter().filter(|r| r.iter().any(|x| x.0 == 0)).count();
    if tails != 1 {
        return Err(format!(
            "non-spherical Gauss code: expected one tail region containing arc 0, found {tails}"
        ));
    }
    Ok(())
}

/// Compare spherical diagrams; auxiliary face data is intentionally ignored.
pub fn compare(a: &GaussCode, b: &GaussCode) -> i32 {
    for (x, y) in [(&a.crossings, &b.crossings), (&a.signs, &b.signs)] {
        if x.len() != y.len() {
            return if x.len() > y.len() { -1 } else { 1 };
        }
        for (&u, &v) in x.iter().zip(y) {
            if u.abs() != v.abs() {
                return if u.abs() > v.abs() { -1 } else { 1 };
            }
            if u != v {
                return if u > v { -1 } else { 1 };
            }
        }
    }
    0
}

/// Symmetry images with all planar auxiliary endpoints discarded/rebuilt.
pub fn symmetry_images(gc: &GaussCode, involution: bool) -> Vec<(&'static str, GaussCode)> {
    let gc = canonical(gc);
    let mut images = vec![
        ("identity", gc.clone()),
        ("mirror", canonical(&mirror(&gc))),
        ("reverse", canonical(&reverse_direction(&gc))),
        (
            "reverse_mirror",
            canonical(&reverse_direction(&mirror(&gc))),
        ),
    ];
    if involution {
        let s = change_sign(&gc);
        let ms = mir_sym(&gc);
        images.extend([
            ("change_sign", canonical(&s)),
            ("reverse_change_sign", canonical(&reverse_direction(&s))),
            ("mir_sym", canonical(&ms)),
            ("reverse_mir_sym", canonical(&reverse_direction(&ms))),
        ]);
    }
    images
}

/// Spherical RI sites: every monogon is removable, including the auxiliary face.
fn search_r1_in_regions(gc: &GaussCode, regs: &[Region]) -> Vec<i32> {
    let mut result = regs
        .iter()
        .filter(|r| r.len() == 1)
        .filter_map(|r| {
            let arc = r[0].0;
            if arc == 0 {
                gc.crossings.last().copied()
            } else {
                gc.crossings.get((arc - 1) as usize).copied()
            }
        })
        .collect::<Vec<_>>();
    result.sort_unstable();
    result.dedup();
    result
}

/// Spherical RI sites: every monogon is removable, including the auxiliary face.
pub fn search_r1(gc: &GaussCode) -> Vec<i32> {
    let gc = canonical(gc);
    let regs = regions(&build_pd(&gc));
    search_r1_in_regions(&gc, &regs)
}

/// Spherical RII sites; endpoint/exterior exclusion is disabled.
fn search_r2_in_regions(gc: &GaussCode, loop_labels: &[i32], regs: &[Region]) -> Vec<[i32; 4]> {
    let mut sentinel = canonical(gc);
    sentinel.endpoints = vec![i32::MAX];
    planar_search_r2(&sentinel, loop_labels, regs)
}

/// Spherical RII sites; endpoint/exterior exclusion is disabled.
pub fn search_r2(gc: &GaussCode) -> Vec<[i32; 4]> {
    let gc = canonical(gc);
    let regs = regions(&build_pd(&gc));
    let loops = search_r1_in_regions(&gc, &regs);
    search_r2_in_regions(&gc, &loops, &regs)
}

/// All candidate spherical RIII sites, including the auxiliary tail face.
pub fn search_r3(gc: &GaussCode, regs: &[Region]) -> (Vec<Vec<[i32; 2]>>, Vec<Region>) {
    let mut sentinel = canonical(gc);
    sentinel.endpoints = vec![i32::MAX];
    find_r3(&sentinel, &regs)
}

/// Spherical RI wrapper with the same argument shape as the planar core.
pub fn remove_r1(gc: &GaussCode, label: i32) -> GaussCode {
    canonical(&planar_remove_r1(gc, label))
}

/// Spherical RII wrapper with the same argument shape as the planar core.
pub fn remove_r2(gc: &GaussCode, site: &[i32; 4], regs: &[Region], out: &Region) -> GaussCode {
    canonical(&planar_remove_r2(gc, site, regs, out))
}

/// Public move vocabulary used by tests and the bounded search.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Move {
    RemoveR1(i32),
    RemoveR2([i32; 4]),
    R3 {
        where_: Vec<[i32; 2]>,
        triangle: Region,
    },
    AddR1 {
        arc: i32,
        sign: i32,
        over: i32,
    },
    AddR2 {
        a: (i32, i32),
        b: (i32, i32),
        over: i32,
        region: i32,
    },
}

fn r2_combos(regs: &[Region]) -> Vec<((i32, i32), (i32, i32))> {
    let mut out = Vec::new();
    for r in regs {
        for i in 0..r.len() {
            for j in i + 1..r.len() {
                if r[i] != r[j] {
                    out.push((r[i], r[j]));
                }
            }
        }
    }
    out
}

/// Enumerate legal spherical moves up to `max_crossings`.
pub fn enumerate_moves(gc: &GaussCode, max_crossings: usize) -> Vec<Move> {
    let gc = canonical(gc);
    let regs = regions(&build_pd(&gc));
    let r1 = search_r1_in_regions(&gc, &regs);
    let r2 = search_r2_in_regions(&gc, &r1, &regs);
    let mut out = r1.into_iter().map(Move::RemoveR1).collect::<Vec<_>>();
    out.extend(r2.into_iter().map(Move::RemoveR2));
    let (r3, tris) = search_r3(&gc, &regs);
    out.extend(
        r3.into_iter()
            .zip(tris)
            .map(|(where_, triangle)| Move::R3 { where_, triangle }),
    );
    let n = gc.crossings.len() / 2;
    if n < max_crossings {
        for arc in 0..=gc.crossings.len() as i32 {
            for sign in [-1, 1] {
                for over in [0, 1] {
                    out.push(Move::AddR1 { arc, sign, over });
                }
            }
        }
    }
    if n.saturating_add(2) <= max_crossings && n > 0 {
        for (a, b) in r2_combos(&regs) {
            for over in [0, 1] {
                for region in [0, 1] {
                    out.push(Move::AddR2 { a, b, over, region });
                }
            }
        }
    }
    out
}

/// Apply one move and recanonicalize the spherical result.
pub fn apply_move(gc: &GaussCode, movement: &Move) -> GaussCode {
    let gc = canonical(gc);
    let regs = regions(&build_pd(&gc));
    let result = match movement {
        Move::RemoveR1(label) => remove_r1(&gc, *label),
        Move::RemoveR2(site) => {
            let out = regs
                .iter()
                .find(|r| r.iter().any(|x| x.0 == 0))
                .cloned()
                .unwrap_or_default();
            remove_r2(&gc, site, &regs, &out)
        }
        Move::R3 { where_, triangle } => apply_r3(&gc, where_, triangle, &regs),
        Move::AddR1 { arc, sign, over } => add_r1(&gc, &regs, (*arc, 1), *sign, *over),
        Move::AddR2 { a, b, over, region } => {
            let out = regs
                .iter()
                .find(|r| r.iter().any(|x| x.0 == 0))
                .cloned()
                .unwrap_or_default();
            add_r2(&gc, &out, a.0, a.1, b.0, b.1, *over, *region)
        }
    };
    canonical(&result)
}

fn reduced_target(
    candidate: &GaussCode,
    original: &GaussCode,
    involution: bool,
) -> Option<GaussCode> {
    // The symmetry maps preserve first-appearance labels. Their only
    // non-spherical data is the auxiliary face, which `compare` ignores, so
    // rebuild the face just once for the selected target.
    let candidate = canonical(candidate);
    let mut images = vec![
        candidate.clone(),
        mirror(&candidate),
        reverse_direction(&candidate),
        reverse_direction(&mirror(&candidate)),
    ];
    if involution {
        let s = change_sign(&candidate);
        let ms = mir_sym(&candidate);
        images.extend([
            s.clone(),
            reverse_direction(&s),
            ms.clone(),
            reverse_direction(&ms),
        ]);
    }
    images
        .into_iter()
        .find(|g| compare(g, original) == 1)
        .map(|g| canonical(&g))
}

/// Deterministic greedy reduction by spherical RI/RII.
pub fn greedy_decreasing(gc: &GaussCode) -> Result<GaussCode, String> {
    let mut current = canonical(gc);
    loop {
        let regs = regions(&build_pd(&current));
        let r1 = search_r1_in_regions(&current, &regs);
        let r2 = search_r2_in_regions(&current, &r1, &regs);
        let next = if let Some(label) = r1.first() {
            apply_move(&current, &Move::RemoveR1(*label))
        } else if let Some(site) = r2.first() {
            apply_move(&current, &Move::RemoveR2(*site))
        } else {
            return Ok(current);
        };
        if next.crossings.len() >= current.crossings.len() {
            return Err("spherical decreasing move did not lower crossing count".into());
        }
        current = next;
    }
}

fn timed_out(deadline: Option<Instant>) -> bool {
    deadline.is_some_and(|d| Instant::now() >= d)
}

/// Existing stochastic breadth of move families, with spherical move rules.
pub fn search_random(
    gc: &GaussCode,
    max_crossings: usize,
    max_depth: usize,
    rng: &mut Rng,
    involution: bool,
    deadline: Option<Instant>,
) -> SearchResult {
    search_random_with_target(gc, max_crossings, max_depth, rng, involution, deadline, reduced_target)
}

fn search_random_with_target(
    gc: &GaussCode,
    max_crossings: usize,
    max_depth: usize,
    rng: &mut Rng,
    involution: bool,
    deadline: Option<Instant>,
    target_fn: fn(&GaussCode, &GaussCode, bool) -> Option<GaussCode>,
) -> SearchResult {
    let original = canonical(gc);
    let mut current = original.clone();
    let cap = max_crossings.max(current.crossings.len() / 2);
    let mut nodes = 0;
    if let Some(target) = target_fn(&current, &original, involution) {
        return SearchResult {
            outcome: SearchOutcome::Reduced { target },
            nodes,
        };
    }
    for _ in 0..max_depth {
        if timed_out(deadline) {
            return SearchResult {
                outcome: SearchOutcome::TimeBudgetExceeded,
                nodes,
            };
        }
        let regs = regions(&build_pd(&current));
        let r1 = search_r1_in_regions(&current, &regs);
        let r2 = search_r2_in_regions(&current, &r1, &regs);
        let (r3, r3_regions) = search_r3(&current, &regs);
        let combos = if current.crossings.len() / 2 + 2 <= cap {
            r2_combos(&regs)
        } else {
            Vec::new()
        };
        let n = current.crossings.len() / 2;
        // Keep the established move-family probabilities. Additions are
        // sampled directly, avoiding construction of every candidate diagram.
        let weights = [
            if n < cap { 0.2 } else { 0.0 },
            if !r1.is_empty() { 0.25 } else { 0.0 },
            if !r2.is_empty() { 0.25 } else { 0.0 },
            if !combos.is_empty() { 0.2 } else { 0.0 },
            if !r3.is_empty() { 0.25 } else { 0.0 },
        ];
        let total = weights.iter().sum::<f64>();
        if total == 0.0 {
            break;
        }
        let mut draw = rng.rand() * total;
        let mut family = weights.iter().rposition(|w| *w > 0.0).unwrap();
        for (i, weight) in weights.iter().enumerate() {
            if draw < *weight {
                family = i;
                break;
            }
            draw -= weight;
        }
        let movement = match family {
            0 => Move::AddR1 {
                arc: rng.choice(current.crossings.len() + 1) as i32,
                sign: [-1, 1][rng.choice(2)],
                over: rng.choice(2) as i32,
            },
            1 => Move::RemoveR1(r1[rng.choice(r1.len())]),
            2 => Move::RemoveR2(r2[rng.choice(r2.len())]),
            3 => {
                let (a, b) = combos[rng.choice(combos.len())];
                Move::AddR2 {
                    a,
                    b,
                    over: rng.choice(2) as i32,
                    region: rng.choice(2) as i32,
                }
            }
            _ => {
                let i = rng.choice(r3.len());
                Move::R3 {
                    where_: r3[i].clone(),
                    triangle: r3_regions[i].clone(),
                }
            }
        };
        current = apply_move(&current, &movement);
        nodes += 1;
        if let Some(target) = target_fn(&current, &original, involution) {
            return SearchResult {
                outcome: SearchOutcome::Reduced { target },
                nodes,
            };
        }
    }
    loop {
        if timed_out(deadline) {
            return SearchResult {
                outcome: SearchOutcome::TimeBudgetExceeded,
                nodes,
            };
        }
        let regs = regions(&build_pd(&current));
        let r1 = search_r1_in_regions(&current, &regs);
        let r2 = search_r2_in_regions(&current, &r1, &regs);
        let moves = r1
            .into_iter()
            .map(Move::RemoveR1)
            .chain(r2.into_iter().map(Move::RemoveR2))
            .collect::<Vec<_>>();
        if moves.is_empty() {
            break;
        }
        current = apply_move(&current, &moves[rng.choice(moves.len())]);
        nodes += 1;
        if let Some(target) = target_fn(&current, &original, involution) {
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

/// Exhaust the bounded spherical move graph.
pub fn search_deterministic(
    gc: &GaussCode,
    max_extra: usize,
    max_nodes: usize,
    involution: bool,
    deadline: Option<Instant>,
) -> SearchResult {
    let original = canonical(gc);
    let cap = original.crossings.len() / 2 + max_extra;
    let mut seen = FxHashSet::default();
    let mut queue = VecDeque::new();
    seen.insert(original.clone());
    queue.push_back(original.clone());
    let mut nodes = 0;
    if let Some(target) = reduced_target(&original, &original, involution) {
        return SearchResult {
            outcome: SearchOutcome::Reduced { target },
            nodes,
        };
    }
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
        for movement in enumerate_moves(&g, cap) {
            if timed_out(deadline) {
                return SearchResult {
                    outcome: SearchOutcome::TimeBudgetExceeded,
                    nodes,
                };
            }
            let next = apply_move(&g, &movement);
            if next.crossings.len() / 2 > cap {
                continue;
            }
            if let Some(target) = reduced_target(&next, &original, involution) {
                return SearchResult {
                    outcome: SearchOutcome::Reduced { target },
                    nodes,
                };
            }
            if seen.insert(next.clone()) {
                queue.push_back(next);
            }
        }
    }
    SearchResult {
        outcome: SearchOutcome::BoundedGraphExhausted,
        nodes,
    }
}

#[cfg(test)]
mod reduced_target_equivalence_tests {
    use super::*;

    fn previous_reduced_target(
        candidate: &GaussCode,
        original: &GaussCode,
        involution: bool,
    ) -> Option<GaussCode> {
        symmetry_images(candidate, involution)
            .into_iter()
            .map(|(_, image)| image)
            .find(|image| compare(image, original) == 1)
    }

    fn assert_same(a: &SearchResult, b: &SearchResult) {
        assert_eq!(a.nodes, b.nodes);
        match (&a.outcome, &b.outcome) {
            (SearchOutcome::Reduced { target: x }, SearchOutcome::Reduced { target: y }) => {
                assert_eq!(x, y);
            }
            (SearchOutcome::RandomBudgetExhausted, SearchOutcome::RandomBudgetExhausted)
            | (SearchOutcome::BoundedGraphExhausted, SearchOutcome::BoundedGraphExhausted)
            | (SearchOutcome::NodeBudgetExceeded, SearchOutcome::NodeBudgetExceeded)
            | (SearchOutcome::TimeBudgetExceeded, SearchOutcome::TimeBudgetExceeded) => {}
            (x, y) => panic!("search outcomes differ: {x:?} vs {y:?}"),
        }
    }

    #[test]
    fn optimized_symmetry_reduction_matches_previous_search() {
        // Start from a valid 2-crossing spherical code and add end-arc RI
        // curls to make valid fixtures spanning 3 through 6 crossings.
        let mut fixtures = Vec::new();
        let mut code = GaussCode::parse("-1 2 1 -2\t--\t0");
        for n in 2..=6 {
            if n > 2 {
                code = apply_move(
                    &code,
                    &Move::AddR1 {
                        arc: 0,
                        sign: if n % 2 == 0 { 1 } else { -1 },
                        over: n as i32 % 2,
                    },
                );
            }
            validate(&code).unwrap();
            fixtures.push(canonical(&code));
        }

        let fast_start = Instant::now();
        let mut fast_elapsed = std::time::Duration::ZERO;
        let mut slow_elapsed = std::time::Duration::ZERO;
        for seed in 0..100u64 {
            let fixture = &fixtures[(seed as usize) % fixtures.len()];
            let involution = seed % 2 == 0;
            let mut fast_rng = Rng::new(seed + 17);
            let start = Instant::now();
            let fast = search_random_with_target(
                fixture,
                7,
                32,
                &mut fast_rng,
                involution,
                None,
                reduced_target,
            );
            fast_elapsed += start.elapsed();

            let mut old_rng = Rng::new(seed + 17);
            let start = Instant::now();
            let old = search_random_with_target(
                fixture,
                7,
                32,
                &mut old_rng,
                involution,
                None,
                previous_reduced_target,
            );
            slow_elapsed += start.elapsed();
            assert_same(&fast, &old);
        }
        eprintln!(
            "reduced_target benchmark: 100 seeded searches; optimized={fast_elapsed:?}, previous={slow_elapsed:?}; wall={:?}",
            fast_start.elapsed()
        );
    }
}
