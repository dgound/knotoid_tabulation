//! Knotoid diagram generator (Phase A: constructive enumeration + realizability).
//!
//! Replaces Knoto-ID's (2n)!-permutation-and-filter approach with direct
//! constructive generation of valid Gauss-code arrangements, then a
//! realizability (planarity) filter. Validated against the cand_5 dataset.

use knotoid::{reverse_direction, GaussCode};
use rayon::prelude::*;
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

/// Orientation-reverse of a (crossings, signs) diagram, canonicalized
/// (relabeled by order of appearance) via the verified `reverse_direction`.
fn reverse_csigns(crossings: &[i32], hand: &[i32]) -> (Vec<i32>, Vec<i32>) {
    let gc = GaussCode {
        crossings: crossings.to_vec(),
        signs: hand.to_vec(),
        endpoints: vec![],
    };
    let r = reverse_direction(&gc);
    (r.crossings, r.signs)
}

/// `--unique` keeps a (crossings, signs) only if it is the lexicographically
/// minimal of its orientation pair (matches the Knoto-ID `-u` rule).
fn is_unique_rep(crossings: &[i32], hand: &[i32]) -> bool {
    let (rc, rs) = reverse_csigns(crossings, hand);
    (crossings.to_vec(), hand.to_vec()) <= (rc, rs)
}

/// Constructively enumerate all valid over/under Gauss-code arrangements with
/// exactly `n` crossings: a length-2n sequence over {±1..±n} where each label
/// appears once as +i and once as -i, the first occurrence of label k precedes
/// that of k+1 (so it starts at ±1 and labels grow in order of appearance).
fn enumerate(n: i32) -> Vec<Vec<i32>> {
    let mut out: Vec<Vec<i32>> = Vec::new();
    let mut seq: Vec<i32> = Vec::with_capacity((2 * n) as usize);
    // open[label] = Some(first_sign) if opened but not yet closed.
    let mut open: Vec<Option<i32>> = vec![None; (n + 1) as usize];
    let mut max_opened: i32 = 0;
    let total = 2 * n;
    backtrack(n, total, &mut seq, &mut open, &mut max_opened, &mut out);
    out
}

fn backtrack(
    n: i32,
    total: i32,
    seq: &mut Vec<i32>,
    open: &mut Vec<Option<i32>>,
    max_opened: &mut i32,
    out: &mut Vec<Vec<i32>>,
) {
    if seq.len() as i32 == total {
        out.push(seq.clone());
        return;
    }
    // Option A: open the next new label (max_opened+1), with sign + or -.
    if *max_opened < n {
        let lab = *max_opened + 1;
        for &s in &[1, -1] {
            seq.push(s * lab);
            open[lab as usize] = Some(s);
            *max_opened += 1;
            backtrack(n, total, seq, open, max_opened, out);
            *max_opened -= 1;
            open[lab as usize] = None;
            seq.pop();
        }
    }
    // Option B: close any currently-open label (second occurrence, opposite sign).
    for lab in 1..=*max_opened {
        if let Some(first_sign) = open[lab as usize] {
            seq.push(-first_sign * lab);
            open[lab as usize] = None;
            backtrack(n, total, seq, open, max_opened, out);
            open[lab as usize] = Some(first_sign);
            seq.pop();
        }
    }
}

/// Realizability (planarity) of an arrangement. Handedness doesn't affect the
/// shadow's planarity, so we test with all-positive signs. The diagram is a
/// valid planar knotoid shadow iff `regions` traces a consistent face structure
/// (exactly two endpoints) and Euler's formula holds.
/// Diagram structure mirroring Knoto-ID's `Crossing`: 4 arcs and 4
/// connected-crossing links per node. Nodes 0..n_real-1 are crossings; the
/// last two are the knotoid's open-end endpoints (only `arc[0]` set).
struct Diagram {
    arc: Vec<[i32; 4]>,
    conn: Vec<[i32; 4]>,
    n_real: usize,
}

fn is_endpoint(d: &Diagram, n: usize) -> bool {
    d.arc[n][0] >= 0 && d.arc[n][1] < 0 && d.arc[n][2] < 0 && d.arc[n][3] < 0
}

/// Build the diagram from an over/under arrangement (all-+ handedness; planarity
/// is handedness-independent). Mirrors `load_…extended_gauss_code` + `initialize`.
fn build_diagram(crossings: &[i32], hand: &[i32]) -> Diagram {
    let n = crossings.len() / 2;
    let mut arc = vec![[-1i32; 4]; n + 2];
    let mut a = 0i32;
    for &tok in crossings {
        let c = (tok.abs() - 1) as usize;
        if tok < 0 {
            // under (below): arc0 = in, arc2 = out
            arc[c][0] = a;
            a += 1;
            arc[c][2] = a;
        } else if hand[c] > 0 {
            // over, positive handedness: arc3 = in, arc1 = out
            arc[c][3] = a;
            a += 1;
            arc[c][1] = a;
        } else {
            // over, negative handedness: arc1 = in, arc3 = out
            arc[c][1] = a;
            a += 1;
            arc[c][3] = a;
        }
    }
    // two open ends: arc 0 (start) and arc 2n (end)
    arc[n][0] = 0;
    arc[n + 1][0] = a; // a == 2n
                       // connected_crossing via the initialize() logic
    let mut arc_nodes: HashMap<i32, Vec<(usize, usize)>> = HashMap::new();
    for node in 0..(n + 2) {
        for i in 0..4 {
            if arc[node][i] >= 0 {
                arc_nodes.entry(arc[node][i]).or_default().push((node, i));
            }
        }
    }
    let mut conn = vec![[-1i32; 4]; n + 2];
    for (_arc, list) in &arc_nodes {
        // each arc joins exactly two (node,pos) by construction
        let (u, pu) = list[0];
        let (v, pv) = list[1];
        conn[u][pu] = v as i32;
        conn[v][pv] = u as i32;
    }
    Diagram {
        arc,
        conn,
        n_real: n,
    }
}

/// Tarjan biconnected components on the simple graph (one edge per crossing
/// pair, self-loops excluded). Returns (component id per unordered edge,
/// articulation-point set). Edge id values are arbitrary; only the partition
/// matters (as in the boost version).
fn biconnected(d: &Diagram) -> (HashMap<(usize, usize), usize>, HashSet<usize>) {
    let nv = d.arc.len();
    // unique simple edges
    let mut edge_id: HashMap<(usize, usize), usize> = HashMap::new();
    let mut edges: Vec<(usize, usize)> = Vec::new();
    let mut adj: Vec<Vec<(usize, usize)>> = vec![Vec::new(); nv]; // (neighbor, edge_id)
    for n1 in 0..nv {
        for i in 0..4 {
            if d.arc[n1][i] >= 0 {
                let n2 = d.conn[n1][i] as usize;
                if n1 == n2 {
                    continue; // self loop: not in graph
                }
                let key = (n1.min(n2), n1.max(n2));
                if !edge_id.contains_key(&key) {
                    let id = edges.len();
                    edge_id.insert(key, id);
                    edges.push(key);
                    adj[n1].push((n2, id));
                    adj[n2].push((n1, id));
                }
            }
        }
    }

    let mut disc = vec![0usize; nv];
    let mut low = vec![0usize; nv];
    let mut visited = vec![false; nv];
    let mut timer = 1usize;
    let mut stack: Vec<usize> = Vec::new(); // edge ids
    let mut comp = vec![usize::MAX; edges.len()];
    let mut comp_id = 0usize;
    let mut artic: HashSet<usize> = HashSet::new();

    // iterative DFS to avoid recursion-depth concerns
    // frame: (u, parent_edge, child_iter_index)
    for s in 0..nv {
        if visited[s] {
            continue;
        }
        let mut framestack: Vec<(usize, i64, usize)> = vec![(s, -1, 0)];
        visited[s] = true;
        disc[s] = timer;
        low[s] = timer;
        timer += 1;
        let mut root_children = 0usize;
        while let Some(&mut (u, parent_edge, ref mut idx)) = framestack.last_mut() {
            if *idx < adj[u].len() {
                let (v, eid) = adj[u][*idx];
                *idx += 1;
                if eid as i64 == parent_edge {
                    continue;
                }
                if !visited[v] {
                    stack.push(eid);
                    if framestack.len() == 1 {
                        root_children += 1;
                    }
                    visited[v] = true;
                    disc[v] = timer;
                    low[v] = timer;
                    timer += 1;
                    framestack.push((v, eid as i64, 0));
                } else if disc[v] < disc[u] {
                    stack.push(eid);
                    low[u] = low[u].min(disc[v]);
                }
            } else {
                // done with u; pop and update parent
                framestack.pop();
                if let Some(&mut (p, _pe, _pi)) = framestack.last_mut() {
                    low[p] = low[p].min(low[u]);
                    // Pop the biconnected component for every child whose subtree
                    // cannot climb above p (true for all of the root's children too).
                    let is_root = framestack.len() == 1;
                    if low[u] >= disc[p] {
                        if !is_root {
                            artic.insert(p); // root articulation handled via root_children
                        }
                        comp_id += 1;
                        while let Some(e) = stack.pop() {
                            comp[e] = comp_id;
                            if e == parent_edge as usize {
                                break;
                            }
                        }
                    }
                }
            }
        }
        // root articulation
        if root_children > 1 {
            artic.insert(s);
        }
        // flush remaining edges of this DFS tree as a component
        if !stack.is_empty() {
            comp_id += 1;
            while let Some(e) = stack.pop() {
                comp[e] = comp_id;
            }
        }
    }

    let mut comp_of_pair: HashMap<(usize, usize), usize> = HashMap::new();
    for (key, id) in &edge_id {
        comp_of_pair.insert(*key, comp[*id]);
    }
    (comp_of_pair, artic)
}

/// Corner index for the (a,b) adjacent-position pair, matching get/set_region:
/// (0,1)->0, (1,2)->1, (2,3)->2, (3,0)->3.
fn corner(a: usize, b: usize) -> usize {
    match (a.min(b), a.max(b)) {
        (0, 1) => 0,
        (1, 2) => 1,
        (2, 3) => 2,
        (0, 3) => 3,
        _ => unreachable!("bad corner ({},{})", a, b),
    }
}

/// Exact port of `PlanarDiagram::create_regions` (general case); returns the
/// per-corner region assignment, or None if the trace is malformed
/// (non-realizable). region[node] = [r(0,1), r(1,2), r(2,3), r(3,0)].
fn trace_regions(d: &Diagram) -> Option<Vec<[i32; 4]>> {
    let nv = d.arc.len();
    let mut region = vec![[-1i32; 4]; nv]; // corners (0,1),(1,2),(2,3),(3,0)
    let mut r = 1i32;
    let guard_limit = (nv * 8 + 16) as i32;
    for n in 0..nv {
        if is_endpoint(d, n) {
            continue;
        }
        for i0 in 0..4 {
            if region[n][corner(i0, (i0 + 3) % 4)] > 0 {
                continue; // already found
            }
            r += 1;
            let mut n0 = n;
            let mut pos_arc1 = (i0 + 3) % 4;
            let mut arc1 = d.arc[n0][pos_arc1];
            let mut n1 = d.conn[n0][pos_arc1] as usize;
            region[n0][corner(i0, (i0 + 3) % 4)] = r;
            let mut steps = 0;
            loop {
                steps += 1;
                if steps > guard_limit {
                    return None; // malformed trace (non-realizable)
                }
                let mut flag_stop = false;
                let mut found = false;
                for i in 0..4 {
                    let hit = d.arc[n1][i] == arc1
                        && d.conn[n1][i] == n0 as i32
                        && !(n1 == n0 && i == pos_arc1);
                    if hit {
                        if is_endpoint(d, n1) {
                            n0 = n1;
                            if region[n1][0] > 0 {
                                flag_stop = true;
                            }
                            region[n1][0] = r;
                            arc1 = d.arc[n1][0];
                            pos_arc1 = 0;
                            n1 = d.conn[n1][0] as usize;
                        } else {
                            n0 = n1;
                            let pos_arc0 = i;
                            pos_arc1 = (i + 3) % 4;
                            if region[n1][corner(pos_arc0, pos_arc1)] > 0 {
                                flag_stop = true;
                            }
                            region[n1][corner(pos_arc0, pos_arc1)] = r;
                            arc1 = d.arc[n1][pos_arc1];
                            n1 = d.conn[n1][pos_arc1] as usize;
                        }
                        found = true;
                        break;
                    }
                }
                if !found {
                    return None; // inconsistent
                }
                if flag_stop {
                    break;
                }
            }
        }
    }
    Some(region)
}

/// Number of distinct regions (faces) F. usize::MAX if the trace is malformed.
fn count_regions(d: &Diagram) -> usize {
    let region = match trace_regions(d) {
        Some(r) => r,
        None => return usize::MAX,
    };
    let mut regs: HashSet<i32> = HashSet::new();
    for n in 0..d.arc.len() {
        if is_endpoint(d, n) {
            if region[n][0] > 0 {
                regs.insert(region[n][0]);
            }
        } else {
            for c in 0..4 {
                if region[n][c] != -1 {
                    regs.insert(region[n][c]);
                }
            }
        }
    }
    regs.len()
}

/// Exact port of `check()`'s topological gate for one handedness: Euler's
/// formula (V-E+F=2, i.e. F=n+1) AND `check_planar`. No heuristics.
fn check_planar(crossings: &[i32], hand: &[i32]) -> bool {
    let d = build_diagram(crossings, hand);
    let n = d.n_real as i32;
    // Euler: V=n+2 (crossings incl. 2 endpoints), E=2n+1 arcs, F=regions.
    let f = count_regions(&d) as i64;
    if (n + 2) as i64 - (2 * n + 1) as i64 + f != 2 {
        return false;
    }
    let (comp_pair, artic) = biconnected(&d);
    let comp_edge = |u: usize, v: usize| -> i64 {
        match comp_pair.get(&(u.min(v), u.max(v))) {
            Some(c) => *c as i64,
            None => -1,
        }
    };

    // 1. self-loop check
    for n1 in 0..d.arc.len() {
        for i in 0..4 {
            if d.arc[n1][i] >= 0 {
                let n2 = d.conn[n1][i] as usize;
                if n1 == n2 && d.arc[n1][i] == d.arc[n1][(i + 2) % 4] {
                    return false;
                }
            }
        }
    }

    // 2. illegal articulation points
    for &n in &artic {
        if is_endpoint(&d, n) {
            continue;
        }
        // skip self-loop crossings (handled above)
        if (0..4).any(|i| d.conn[n][i] == n as i32) {
            continue;
        }
        let bc: Vec<i64> = (0..4)
            .map(|i| comp_edge(n, d.conn[n][i] as usize))
            .collect();
        if bc[0] == bc[2] && bc[1] == bc[3] && bc[0] != bc[1] {
            return false;
        }
    }

    // 3. candidate faces of biconnected subgraphs must be simple cycles
    let nv = d.arc.len();
    let mut done = vec![false; nv * 4];
    for n0 in 0..d.n_real {
        for i0 in 0..4 {
            if done[n0 * 4 + i0] {
                continue;
            }
            if d.conn[n0][i0] == n0 as i32 {
                continue; // self loop
            }
            if d.arc[n0][i0] < 0 {
                continue;
            }
            done[n0 * 4 + i0] = true;
            let bicomp = comp_edge(n0, d.conn[n0][i0] as usize);
            let mut n1 = n0;
            let mut i1 = i0;
            let mut face: HashSet<usize> = HashSet::new();
            loop {
                done[n1 * 4 + i1] = true;
                if !face.insert(n1) {
                    return false; // not a simple cycle -> non-planar
                }
                let n2 = d.conn[n1][i1] as usize;
                let mut i2: i64 = -1;
                for i in 0..4 {
                    if d.arc[n2][i] == d.arc[n1][i1]
                        && d.conn[n2][i] == n1 as i32
                        && !(n1 == n2 && i1 == i)
                    {
                        if is_endpoint(&d, n2) {
                            i2 = 0;
                        } else {
                            let mut j = (i + 3) % 4;
                            while d.conn[n2][j] == n2 as i32
                                || bicomp != comp_edge(n2, d.conn[n2][j] as usize)
                            {
                                j = (j + 3) % 4;
                            }
                            i2 = j as i64;
                        }
                        break;
                    }
                }
                if i2 < 0 {
                    // mirrors the C++ "ERROR i2<0" (shouldn't happen)
                    return false;
                }
                if n2 == n0 && i2 as usize == i0 {
                    break;
                }
                n1 = n2;
                i1 = i2 as usize;
            }
        }
    }
    true
}

/// All handedness assignments (each a vec of +-1) for which the diagram is
/// realizable, i.e. passes the exact check() gate.
fn passing_handedness(crossings: &[i32]) -> Vec<Vec<i32>> {
    let n = crossings.len() / 2;
    let mut out = Vec::new();
    for mask in 0u32..(1u32 << n) {
        let hand: Vec<i32> = (0..n)
            .map(|i| if (mask >> i) & 1 == 1 { 1 } else { -1 })
            .collect();
        if check_planar(crossings, &hand) {
            out.push(hand);
        }
    }
    out
}

fn signs_str(hand: &[i32]) -> String {
    hand.iter()
        .map(|&s| if s == 1 { '+' } else { '-' })
        .collect()
}

/// For a realizable (crossings, hand): the sorted arc-label set of each region
/// (= each exterior-region choice for the planar fan-out).
fn region_arc_sets(crossings: &[i32], hand: &[i32]) -> Vec<Vec<i32>> {
    let d = build_diagram(crossings, hand);
    let region = trace_regions(&d).expect("passing handedness must trace");
    let mut by_region: HashMap<i32, std::collections::BTreeSet<i32>> = HashMap::new();
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            let id = region[n][0];
            if id > 0 {
                by_region.entry(id).or_default().insert(d.arc[n][0]);
            }
        } else {
            for c in 0..4 {
                let id = region[n][c];
                if id > 0 {
                    let e = by_region.entry(id).or_default();
                    e.insert(d.arc[n][c]);
                    e.insert(d.arc[n][(c + 1) % 4]);
                }
            }
        }
    }
    by_region
        .values()
        .map(|s| s.iter().copied().collect())
        .collect()
}

// ============================================================================
// End-specified quandle coloring invariant (Elhamdadi-Moltmaker-Saito, "Planar
// equivalence of knotoids and quandle invariants", Section 3) for the dihedral
// quandle R_q.  This is a *planar* knotoid invariant: it records, for each
// quandle coloring, the colors of the region at infinity, the region at the
// tail, and the region at the head.  No per-crossing specified region / cocycle
// is involved (that is the harder 3-cocycle of Section 5.2).
// ============================================================================

fn uf_find(parent: &mut [usize], x: usize) -> usize {
    let mut r = x;
    while parent[r] != r {
        r = parent[r];
    }
    let mut c = x;
    while parent[c] != c {
        let nxt = parent[c];
        parent[c] = r;
        c = nxt;
    }
    r
}

/// Distribution over triples (C(R_inf), C(R_iota), C(R_tau)) of dihedral-R_q
/// end-specified colorings. Returns None if the diagram is non-realizable or no
/// region has boundary arc-set equal to `ext_arcs` (the exterior region).
fn end_specified(
    crossings: &[i32],
    hand: &[i32],
    ext_arcs: &[i32],
    q: i32,
) -> Option<BTreeMap<(i32, i32, i32), u64>> {
    let d = build_diagram(crossings, hand);
    let region = trace_regions(&d)?;
    let nc = d.n_real; // crossings; tail node = nc, head node = nc+1
    let num_arcs = 2 * nc + 1; // arc labels 0..2nc == positions

    // distinct region ids -> 0..nreg-1
    let mut ids: Vec<i32> = Vec::new();
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                ids.push(region[n][0]);
            }
        } else {
            for k in 0..4 {
                if region[n][k] > 0 {
                    ids.push(region[n][k]);
                }
            }
        }
    }
    ids.sort_unstable();
    ids.dedup();
    let ridx: HashMap<i32, usize> = ids.iter().enumerate().map(|(i, &id)| (id, i)).collect();
    let nreg = ids.len();
    if nreg == 0 {
        return None;
    }

    // arc -> distinct adjacent region indices (arc at position p is flanked by
    // corners region[n][p] and region[n][(p+3)%4]).
    let mut arc_regs: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); num_arcs];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            let a = d.arc[n][0];
            if a >= 0 && region[n][0] > 0 {
                arc_regs[a as usize].insert(ridx[&region[n][0]]);
            }
        } else {
            for p in 0..4 {
                let a = d.arc[n][p];
                if a < 0 {
                    continue;
                }
                for &id in &[region[n][p], region[n][(p + 3) % 4]] {
                    if id > 0 {
                        arc_regs[a as usize].insert(ridx[&id]);
                    }
                }
            }
        }
    }

    // region index -> boundary arc set, to locate R_inf via ext_arcs
    let cpos = [(0usize, 1usize), (1, 2), (2, 3), (3, 0)];
    let mut reg_arcs: Vec<BTreeSet<i32>> = vec![BTreeSet::new(); nreg];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                reg_arcs[ridx[&region[n][0]]].insert(d.arc[n][0]);
            }
        } else {
            for k in 0..4 {
                let id = region[n][k];
                if id > 0 {
                    let (p1, p2) = cpos[k];
                    reg_arcs[ridx[&id]].insert(d.arc[n][p1]);
                    reg_arcs[ridx[&id]].insert(d.arc[n][p2]);
                }
            }
        }
    }
    let ext_set: BTreeSet<i32> = ext_arcs.iter().copied().collect();
    let r_inf = (0..nreg).find(|&ri| reg_arcs[ri] == ext_set)?;
    if region[nc][0] <= 0 || region[nc + 1][0] <= 0 {
        return None;
    }
    let r_iota = ridx[&region[nc][0]];
    let r_tau = ridx[&region[nc + 1][0]];

    // merge over-strand arcs (over color unchanged): arc[c][1] ~ arc[c][3]
    let mut parent: Vec<usize> = (0..num_arcs).collect();
    for c in 0..nc {
        let (a1, a3) = (d.arc[c][1], d.arc[c][3]);
        if a1 >= 0 && a3 >= 0 {
            let r1 = uf_find(&mut parent, a1 as usize);
            let r3 = uf_find(&mut parent, a3 as usize);
            parent[r1] = r3;
        }
    }
    let mut reps = vec![0usize; num_arcs];
    for a in 0..num_arcs {
        reps[a] = uf_find(&mut parent, a);
    }
    let mut rep_list = reps.clone();
    rep_list.sort_unstable();
    rep_list.dedup();
    let repidx: HashMap<usize, usize> = rep_list.iter().enumerate().map(|(i, &r)| (r, i)).collect();
    let nfree = rep_list.len();
    let arc_rep: Vec<usize> = (0..num_arcs).map(|a| repidx[&reps[a]]).collect();

    // crossing under-relations on merged classes: under_out = 2*over - under_in
    let rels: Vec<(usize, usize, usize)> = (0..nc)
        .map(|c| {
            (
                arc_rep[d.arc[c][0] as usize],
                arc_rep[d.arc[c][1] as usize],
                arc_rep[d.arc[c][2] as usize],
            )
        })
        .collect();

    // interior arcs (exactly 2 regions) for region-color propagation
    let edges: Vec<(usize, usize, usize)> = (0..num_arcs)
        .filter(|&a| arc_regs[a].len() == 2)
        .map(|a| {
            let v: Vec<usize> = arc_regs[a].iter().copied().collect();
            (arc_rep[a], v[0], v[1])
        })
        .collect();

    let qm = q as i64;
    let total: u64 = (q as u64).pow(nfree as u32);
    let mut color = vec![0i64; nfree];
    let mut dist: BTreeMap<(i32, i32, i32), u64> = BTreeMap::new();
    for code0 in 0..total {
        let mut code = code0;
        for j in 0..nfree {
            color[j] = (code % q as u64) as i64;
            code /= q as u64;
        }
        if !rels
            .iter()
            .all(|&(ui, ov, uo)| (2 * color[ov] - color[ui]).rem_euclid(qm) == color[uo])
        {
            continue;
        }
        // region coloring: seed region at tail = color of arc 0, propagate
        let mut rc = vec![-1i64; nreg];
        rc[r_iota] = color[arc_rep[0]];
        let mut changed = true;
        let mut bad = false;
        while changed && !bad {
            changed = false;
            for &(arep, r1, r2) in &edges {
                let ca = color[arep];
                if rc[r1] != -1 && rc[r2] == -1 {
                    rc[r2] = (2 * ca - rc[r1]).rem_euclid(qm);
                    changed = true;
                } else if rc[r2] != -1 && rc[r1] == -1 {
                    rc[r1] = (2 * ca - rc[r2]).rem_euclid(qm);
                    changed = true;
                } else if rc[r1] != -1
                    && rc[r2] != -1
                    && (rc[r1] + rc[r2]).rem_euclid(qm) != (2 * ca).rem_euclid(qm)
                {
                    bad = true;
                }
            }
        }
        if bad || rc.iter().any(|&c| c == -1) {
            continue;
        }
        *dist
            .entry((rc[r_inf] as i32, rc[r_iota] as i32, rc[r_tau] as i32))
            .or_insert(0) += 1;
    }
    Some(dist)
}

fn invariant_string(dist: &BTreeMap<(i32, i32, i32), u64>) -> String {
    dist.iter()
        .map(|((a, b, c), n)| format!("({},{},{}):{}", a, b, c, n))
        .collect::<Vec<_>>()
        .join(";")
}

/// Mochizuki representative for the EMS 3-cocycle over R_p, in shifted
/// coordinates theta(x, y, u) for the local EMS tuple psi(u, x, y).
/// The first two arguments are the arc colors, so R1 degeneracy is theta(a,a,u)=0.
fn psi_p(x: i64, y: i64, u: i64, p: i64) -> i64 {
    let pw = |b: i64| -> i128 {
        let mut r = 1i128;
        for _ in 0..p {
            r *= b as i128;
        }
        r
    };
    let br = pw(2 * u - y) + pw(y) - pw(2 * u);
    let qd = br / p as i128;
    (((x - y) as i128) * qd).rem_euclid(p as i128) as i64
}

/// Local convention for the planar Mochizuki 3-cocycle.
///
/// EMS Definition 5.2 writes the local cochain tuple as `(u_j, x_j, y_j)`.
/// The Mochizuki polynomial above is the same representative in shifted
/// coordinates `(x_j, y_j, u_j)`. In the port layout used by `build_diagram`,
/// the source corner and its adjacent under half-arc are sign-dependent.
#[derive(Clone, Copy)]
struct CocycleConvention {
    src_pos: usize,
    src_neg: usize,
    under_pos: usize,
    under_neg: usize,
    over: usize,
}

const DEFAULT_COCYCLE_CONVENTION: CocycleConvention = CocycleConvention {
    // Region corner at the local EMS source for positive/negative crossings.
    src_pos: 2,
    src_neg: 0,
    // Under half-arc adjacent to that source corner.
    under_pos: 2,
    under_neg: 0,
    // Either over port is equivalent after the over-strand union.
    over: 1,
};

fn crossing_cocycle_data(
    d: &Diagram,
    region: &[[i32; 4]],
    ridx: &HashMap<i32, usize>,
    arc_rep: &[usize],
    hand: &[i32],
    c: usize,
    conv: CocycleConvention,
) -> Option<(i64, usize, usize, usize)> {
    let (source_corner, under_port) = if hand[c] > 0 {
        (conv.src_pos, conv.under_pos)
    } else {
        (conv.src_neg, conv.under_neg)
    };
    let sid = region[c][source_corner];
    if sid <= 0 {
        return None;
    }
    Some((
        hand[c] as i64,
        *ridx.get(&sid)?,
        arc_rep[d.arc[c][under_port] as usize],
        arc_rep[d.arc[c][conv.over] as usize],
    ))
}

/// Planar quandle 3-cocycle invariant of EMS Section 5.2: for each
/// end-specified coloring, weight = sum over crossings of
/// eps_c * theta(x_j, y_j, source-region) mod p. This is EMS's
/// psi(source-region, x_j, y_j) written in Mochizuki's shifted coordinates.
/// Returns triple -> (weight -> count).
fn cocycle_dist(
    crossings: &[i32],
    hand: &[i32],
    ext_arcs: &[i32],
    p: i32,
    conv: CocycleConvention,
) -> Option<BTreeMap<(i32, i32, i32), BTreeMap<i64, u64>>> {
    let d = build_diagram(crossings, hand);
    let region = trace_regions(&d)?;
    let nc = d.n_real;
    let num_arcs = 2 * nc + 1;
    let mut ids: Vec<i32> = Vec::new();
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                ids.push(region[n][0]);
            }
        } else {
            for k in 0..4 {
                if region[n][k] > 0 {
                    ids.push(region[n][k]);
                }
            }
        }
    }
    ids.sort_unstable();
    ids.dedup();
    let ridx: HashMap<i32, usize> = ids.iter().enumerate().map(|(i, &id)| (id, i)).collect();
    let nreg = ids.len();
    if nreg == 0 {
        return None;
    }
    let mut arc_regs: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); num_arcs];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            let a = d.arc[n][0];
            if a >= 0 && region[n][0] > 0 {
                arc_regs[a as usize].insert(ridx[&region[n][0]]);
            }
        } else {
            for pp in 0..4 {
                let a = d.arc[n][pp];
                if a < 0 {
                    continue;
                }
                for &id in &[region[n][pp], region[n][(pp + 3) % 4]] {
                    if id > 0 {
                        arc_regs[a as usize].insert(ridx[&id]);
                    }
                }
            }
        }
    }
    let cpos = [(0usize, 1usize), (1, 2), (2, 3), (3, 0)];
    let mut reg_arcs: Vec<BTreeSet<i32>> = vec![BTreeSet::new(); nreg];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                reg_arcs[ridx[&region[n][0]]].insert(d.arc[n][0]);
            }
        } else {
            for k in 0..4 {
                let id = region[n][k];
                if id > 0 {
                    let (a, b) = cpos[k];
                    reg_arcs[ridx[&id]].insert(d.arc[n][a]);
                    reg_arcs[ridx[&id]].insert(d.arc[n][b]);
                }
            }
        }
    }
    let ext_set: BTreeSet<i32> = ext_arcs.iter().copied().collect();
    let r_inf = (0..nreg).find(|&ri| reg_arcs[ri] == ext_set)?;
    if region[nc][0] <= 0 || region[nc + 1][0] <= 0 {
        return None;
    }
    let r_iota = ridx[&region[nc][0]];
    let r_tau = ridx[&region[nc + 1][0]];
    let mut parent: Vec<usize> = (0..num_arcs).collect();
    for c in 0..nc {
        let (a1, a3) = (d.arc[c][1], d.arc[c][3]);
        if a1 >= 0 && a3 >= 0 {
            let r1 = uf_find(&mut parent, a1 as usize);
            let r3 = uf_find(&mut parent, a3 as usize);
            parent[r1] = r3;
        }
    }
    let mut reps = vec![0usize; num_arcs];
    for a in 0..num_arcs {
        reps[a] = uf_find(&mut parent, a);
    }
    let mut rep_list = reps.clone();
    rep_list.sort_unstable();
    rep_list.dedup();
    let repidx: HashMap<usize, usize> = rep_list.iter().enumerate().map(|(i, &r)| (r, i)).collect();
    let nfree = rep_list.len();
    let arc_rep: Vec<usize> = (0..num_arcs).map(|a| repidx[&reps[a]]).collect();
    let rels: Vec<(usize, usize, usize)> = (0..nc)
        .map(|c| {
            (
                arc_rep[d.arc[c][0] as usize],
                arc_rep[d.arc[c][1] as usize],
                arc_rep[d.arc[c][2] as usize],
            )
        })
        .collect();
    let edges: Vec<(usize, usize, usize)> = (0..num_arcs)
        .filter(|&a| arc_regs[a].len() == 2)
        .map(|a| {
            let v: Vec<usize> = arc_regs[a].iter().copied().collect();
            (arc_rep[a], v[0], v[1])
        })
        .collect();
    // per-crossing data: (sign, source region index, under arc-rep, over arc-rep).
    let cdata: Vec<(i64, usize, usize, usize)> = (0..nc)
        .map(|c| crossing_cocycle_data(&d, &region, &ridx, &arc_rep, hand, c, conv))
        .collect::<Option<Vec<_>>>()?;

    let qm = p as i64;
    let total: u64 = (p as u64).pow(nfree as u32);
    let mut color = vec![0i64; nfree];
    let mut dist: BTreeMap<(i32, i32, i32), BTreeMap<i64, u64>> = BTreeMap::new();
    for code0 in 0..total {
        let mut code = code0;
        for j in 0..nfree {
            color[j] = (code % p as u64) as i64;
            code /= p as u64;
        }
        if !rels
            .iter()
            .all(|&(ui, ov, uo)| (2 * color[ov] - color[ui]).rem_euclid(qm) == color[uo])
        {
            continue;
        }
        let mut rc = vec![-1i64; nreg];
        rc[r_iota] = color[arc_rep[0]];
        let mut changed = true;
        let mut bad = false;
        while changed && !bad {
            changed = false;
            for &(arep, r1, r2) in &edges {
                let ca = color[arep];
                if rc[r1] != -1 && rc[r2] == -1 {
                    rc[r2] = (2 * ca - rc[r1]).rem_euclid(qm);
                    changed = true;
                } else if rc[r2] != -1 && rc[r1] == -1 {
                    rc[r1] = (2 * ca - rc[r2]).rem_euclid(qm);
                    changed = true;
                } else if rc[r1] != -1
                    && rc[r2] != -1
                    && (rc[r1] + rc[r2]).rem_euclid(qm) != (2 * ca).rem_euclid(qm)
                {
                    bad = true;
                }
            }
        }
        if bad || rc.iter().any(|&c| c == -1) {
            continue;
        }
        let mut weight = 0i64;
        for &(eps, sidx, under_rep, over_rep) in &cdata {
            let w = psi_p(color[under_rep], color[over_rep], rc[sidx], qm);
            weight = (weight + eps * w).rem_euclid(qm);
        }
        let key = (rc[r_inf] as i32, rc[r_iota] as i32, rc[r_tau] as i32);
        *dist.entry(key).or_default().entry(weight).or_insert(0) += 1;
    }
    Some(dist)
}

/// Diagnostic: dump per-crossing region colors (all 4 corners) and arc colors
/// (all 4 ports) for every coloring matching the target triple. Used to pin the
/// source-region / argument convention against the paper's worked weights.
fn cocycle_diag(
    crossings: &[i32],
    hand: &[i32],
    ext_arcs: &[i32],
    p: i32,
    target: (i32, i32, i32),
) {
    let d = build_diagram(crossings, hand);
    let region = trace_regions(&d).expect("realizable");
    let nc = d.n_real;
    let num_arcs = 2 * nc + 1;
    let mut ids: Vec<i32> = Vec::new();
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                ids.push(region[n][0]);
            }
        } else {
            for k in 0..4 {
                if region[n][k] > 0 {
                    ids.push(region[n][k]);
                }
            }
        }
    }
    ids.sort_unstable();
    ids.dedup();
    let ridx: HashMap<i32, usize> = ids.iter().enumerate().map(|(i, &id)| (id, i)).collect();
    let nreg = ids.len();
    let mut arc_regs: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); num_arcs];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            let a = d.arc[n][0];
            if a >= 0 && region[n][0] > 0 {
                arc_regs[a as usize].insert(ridx[&region[n][0]]);
            }
        } else {
            for pp in 0..4 {
                let a = d.arc[n][pp];
                if a < 0 {
                    continue;
                }
                for &id in &[region[n][pp], region[n][(pp + 3) % 4]] {
                    if id > 0 {
                        arc_regs[a as usize].insert(ridx[&id]);
                    }
                }
            }
        }
    }
    let cpos = [(0usize, 1usize), (1, 2), (2, 3), (3, 0)];
    let mut reg_arcs: Vec<BTreeSet<i32>> = vec![BTreeSet::new(); nreg];
    for n in 0..d.arc.len() {
        if is_endpoint(&d, n) {
            if region[n][0] > 0 {
                reg_arcs[ridx[&region[n][0]]].insert(d.arc[n][0]);
            }
        } else {
            for k in 0..4 {
                let id = region[n][k];
                if id > 0 {
                    let (a, b) = cpos[k];
                    reg_arcs[ridx[&id]].insert(d.arc[n][a]);
                    reg_arcs[ridx[&id]].insert(d.arc[n][b]);
                }
            }
        }
    }
    let ext_set: BTreeSet<i32> = ext_arcs.iter().copied().collect();
    let r_inf = (0..nreg)
        .find(|&ri| reg_arcs[ri] == ext_set)
        .expect("R_inf");
    let r_iota = ridx[&region[nc][0]];
    let r_tau = ridx[&region[nc + 1][0]];
    let mut parent: Vec<usize> = (0..num_arcs).collect();
    for c in 0..nc {
        let (a1, a3) = (d.arc[c][1], d.arc[c][3]);
        if a1 >= 0 && a3 >= 0 {
            let r1 = uf_find(&mut parent, a1 as usize);
            let r3 = uf_find(&mut parent, a3 as usize);
            parent[r1] = r3;
        }
    }
    let mut reps = vec![0usize; num_arcs];
    for a in 0..num_arcs {
        reps[a] = uf_find(&mut parent, a);
    }
    let mut rep_list = reps.clone();
    rep_list.sort_unstable();
    rep_list.dedup();
    let repidx: HashMap<usize, usize> = rep_list.iter().enumerate().map(|(i, &r)| (r, i)).collect();
    let nfree = rep_list.len();
    let arc_rep: Vec<usize> = (0..num_arcs).map(|a| repidx[&reps[a]]).collect();
    let rels: Vec<(usize, usize, usize)> = (0..nc)
        .map(|c| {
            (
                arc_rep[d.arc[c][0] as usize],
                arc_rep[d.arc[c][1] as usize],
                arc_rep[d.arc[c][2] as usize],
            )
        })
        .collect();
    let edges: Vec<(usize, usize, usize)> = (0..num_arcs)
        .filter(|&a| arc_regs[a].len() == 2)
        .map(|a| {
            let v: Vec<usize> = arc_regs[a].iter().copied().collect();
            (arc_rep[a], v[0], v[1])
        })
        .collect();
    let qm = p as i64;
    let total: u64 = (p as u64).pow(nfree as u32);
    let mut color = vec![0i64; nfree];
    for code0 in 0..total {
        let mut code = code0;
        for j in 0..nfree {
            color[j] = (code % p as u64) as i64;
            code /= p as u64;
        }
        if !rels
            .iter()
            .all(|&(ui, ov, uo)| (2 * color[ov] - color[ui]).rem_euclid(qm) == color[uo])
        {
            continue;
        }
        let mut rc = vec![-1i64; nreg];
        rc[r_iota] = color[arc_rep[0]];
        let mut changed = true;
        let mut bad = false;
        while changed && !bad {
            changed = false;
            for &(arep, r1, r2) in &edges {
                let ca = color[arep];
                if rc[r1] != -1 && rc[r2] == -1 {
                    rc[r2] = (2 * ca - rc[r1]).rem_euclid(qm);
                    changed = true;
                } else if rc[r2] != -1 && rc[r1] == -1 {
                    rc[r1] = (2 * ca - rc[r2]).rem_euclid(qm);
                    changed = true;
                } else if rc[r1] != -1
                    && rc[r2] != -1
                    && (rc[r1] + rc[r2]).rem_euclid(qm) != (2 * ca).rem_euclid(qm)
                {
                    bad = true;
                }
            }
        }
        if bad || rc.iter().any(|&c| c == -1) {
            continue;
        }
        let key = (rc[r_inf] as i32, rc[r_iota] as i32, rc[r_tau] as i32);
        if key != target {
            continue;
        }
        println!("coloring with triple {:?}:", key);
        for c in 0..nc {
            let regc: Vec<i64> = (0..4)
                .map(|k| {
                    let id = region[c][k];
                    if id > 0 {
                        rc[ridx[&id]]
                    } else {
                        -9
                    }
                })
                .collect();
            let arcc: Vec<i64> = (0..4)
                .map(|port| color[arc_rep[d.arc[c][port] as usize]])
                .collect();
            println!("  crossing {} sign {:+} | region@corner[0..3]={:?} | arc@port[in_under,out_over,out_under,in_over]={:?}",
                     c, hand[c], regc, arcc);
        }
    }
}

fn parse_i32_list(s: &str) -> Option<Vec<i32>> {
    s.split_whitespace().map(|x| x.parse().ok()).collect()
}

fn parse_signs(s: &str, nc: usize) -> Option<Vec<i32>> {
    let s = s.trim();
    if s.chars().count() != nc {
        return None;
    }
    s.chars()
        .map(|ch| match ch {
            '+' => Some(1),
            '-' => Some(-1),
            _ => None,
        })
        .collect()
}

fn parse_shadow_line(line: &str) -> Option<(Vec<i32>, Vec<i32>, Vec<i32>)> {
    let cols: Vec<&str> = line.split('\t').collect();
    if cols.len() < 3 {
        return None;
    }
    let crossings = parse_i32_list(cols[0])?;
    let nc = crossings.len() / 2;
    if crossings.len() != 2 * nc {
        return None;
    }
    let hand = parse_signs(cols[1], nc)?;
    let ext = parse_i32_list(cols[2])?;
    Some((crossings, hand, ext))
}

fn cdist_string(dist: &BTreeMap<(i32, i32, i32), BTreeMap<i64, u64>>) -> String {
    dist.iter()
        .map(|((a, b, c), wm)| {
            let ws: Vec<String> = wm.iter().map(|(w, n)| format!("u^{}*{}", w, n)).collect();
            format!("({},{},{}):[{}]", a, b, c, ws.join("+"))
        })
        .collect::<Vec<_>>()
        .join(";")
}

fn main() {
    // `cocyclesearch <corpus> <p>`: corpus is a base diagram (line 1) followed by
    // R1-equivalent variants. Searches source corners and x_j choices for
    // R1-invariance of the shifted-coordinate Mochizuki representative.
    if std::env::args().nth(1).as_deref() == Some("cocyclesearch") {
        let path = std::env::args().nth(2).unwrap();
        let p: i32 = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(5);
        let text = std::fs::read_to_string(&path).unwrap();
        let rows: Vec<(Vec<i32>, Vec<i32>, Vec<i32>)> = text
            .lines()
            .filter(|l| !l.trim().is_empty())
            .filter_map(parse_shadow_line)
            .collect();
        println!("corpus: {} R1-equivalent diagrams, p={}", rows.len(), p);
        // Weight multiset (triple-agnostic) isolates source-region correctness from
        // R_inf tracking. weight -> total count over all colorings.
        let weight_ms = |d: &BTreeMap<(i32, i32, i32), BTreeMap<i64, u64>>| -> BTreeMap<i64, u64> {
            let mut m: BTreeMap<i64, u64> = BTreeMap::new();
            for wm in d.values() {
                for (&w, &n) in wm {
                    *m.entry(w).or_insert(0) += n;
                }
            }
            m
        };
        // Search source corner per sign (srcp, srcn in 0..4) coupled with the
        // under-port per sign (xp, xn in {0,2}); over-arg is port 1 (over color).
        let mut found = 0;
        for srcp in 0..4 {
            for srcn in 0..4 {
                for &xp in &[0usize, 2] {
                    for &xn in &[0usize, 2] {
                        let conv = CocycleConvention {
                            src_pos: srcp,
                            src_neg: srcn,
                            under_pos: xp,
                            under_neg: xn,
                            over: DEFAULT_COCYCLE_CONVENTION.over,
                        };
                        let dists: Vec<_> = rows
                            .iter()
                            .map(|(c, h, e)| cocycle_dist(c, h, e, p, conv))
                            .collect();
                        if dists.iter().any(|d| d.is_none()) {
                            continue;
                        }
                        let base_ms = weight_ms(dists[0].as_ref().unwrap());
                        let ms_inv = dists[1..]
                            .iter()
                            .all(|d| weight_ms(d.as_ref().unwrap()) == base_ms);
                        let nontrivial = base_ms.keys().any(|&w| w != 0);
                        if ms_inv && nontrivial {
                            found += 1;
                            let s: Vec<String> = base_ms
                                .iter()
                                .map(|(w, n)| format!("u^{}*{}", w, n))
                                .collect();
                            println!(
                                "R1-INVARIANT srcp={} srcn={} xp={} xn={} | base weights: {}",
                                srcp,
                                srcn,
                                xp,
                                xn,
                                s.join("+")
                            );
                        }
                    }
                }
            }
        }
        println!("R1-invariant + nontrivial conventions: {}", found);
        return;
    }
    // `cocyclediag <corpus> <p> <a> <b> <c>`: dump per-crossing region/arc colors
    // for colorings of the first line matching triple (a,b,c).
    if std::env::args().nth(1).as_deref() == Some("cocyclediag") {
        let path = std::env::args().nth(2).unwrap();
        let p: i32 = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(5);
        let a: i32 = std::env::args()
            .nth(4)
            .map(|s| s.parse().unwrap())
            .unwrap_or(0);
        let b: i32 = std::env::args()
            .nth(5)
            .map(|s| s.parse().unwrap())
            .unwrap_or(0);
        let cc: i32 = std::env::args()
            .nth(6)
            .map(|s| s.parse().unwrap())
            .unwrap_or(0);
        let text = std::fs::read_to_string(&path).unwrap();
        let line = text.lines().find(|l| !l.trim().is_empty()).unwrap();
        let (cr, h, e) = parse_shadow_line(line).unwrap();
        cocycle_diag(&cr, &h, &e, p, (a, b, cc));
        return;
    }
    // `cocycle <corpus> <p> [srcp srcn xp xn]`: planar 3-cocycle output per line.
    // Convention defaults to the EMS/Mochizuki shifted-coordinate convention.
    if std::env::args().nth(1).as_deref() == Some("cocycle") {
        let path = std::env::args().nth(2).unwrap();
        let p: i32 = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(5);
        let getp = |i: usize, dflt: usize| {
            std::env::args()
                .nth(i)
                .map(|s| s.parse().unwrap())
                .unwrap_or(dflt)
        };
        let conv = CocycleConvention {
            src_pos: getp(4, DEFAULT_COCYCLE_CONVENTION.src_pos),
            src_neg: getp(5, DEFAULT_COCYCLE_CONVENTION.src_neg),
            under_pos: getp(6, DEFAULT_COCYCLE_CONVENTION.under_pos),
            under_neg: getp(7, DEFAULT_COCYCLE_CONVENTION.under_neg),
            over: DEFAULT_COCYCLE_CONVENTION.over,
        };
        let text = std::fs::read_to_string(&path).unwrap();
        for line in text.lines() {
            if line.trim().is_empty() {
                continue;
            }
            match parse_shadow_line(line) {
                Some((c, h, e)) => match cocycle_dist(&c, &h, &e, p, conv) {
                    Some(d) => println!("{}\t{}", line, cdist_string(&d)),
                    None => println!("{}\tNO_RINF_OR_NONREALIZABLE", line),
                },
                None => println!("{}\tBADLINE", line),
            }
        }
        return;
    }
    // `shadow <corpus> <q>`: end-specified R_q coloring invariant for each line
    // "crossings \t signs \t exterior-region [\t ...]".
    if std::env::args().nth(1).as_deref() == Some("shadow") {
        let path = std::env::args().nth(2).expect("usage: shadow <corpus> <q>");
        let q: i32 = std::env::args()
            .nth(3)
            .map(|s| s.parse().unwrap())
            .unwrap_or(3);
        let text = std::fs::read_to_string(&path).expect("read corpus");
        for line in text.lines() {
            if line.trim().is_empty() {
                continue;
            }
            let (crossings, hand, ext) = match parse_shadow_line(line) {
                Some(row) => row,
                None => {
                    println!("{}\tBADLINE", line);
                    continue;
                }
            };
            match end_specified(&crossings, &hand, &ext, q) {
                Some(dist) => println!("{}\t{}", line, invariant_string(&dist)),
                None => println!("{}\tNO_RINF_OR_NONREALIZABLE", line),
            }
        }
        return;
    }
    // Diagnostic: `checkone <c1,c2,...> <signs>` reports realizability of one
    // Gauss code (signs indexed by crossing number, default all +).
    if std::env::args().nth(1).as_deref() == Some("checkone") {
        let cs: Vec<i32> = std::env::args()
            .nth(2)
            .unwrap()
            .split(',')
            .map(|x| x.trim().parse().unwrap())
            .collect();
        let n = cs.len() / 2;
        let sgn = std::env::args().nth(3).unwrap_or_else(|| "+".repeat(n));
        let hand = match parse_signs(&sgn, n) {
            Some(h) => h,
            None => {
                println!("BAD_SIGNS: expected exactly {} characters of +/-", n);
                return;
            }
        };
        let d = build_diagram(&cs, &hand);
        println!("crossings={:?} hand={:?}", cs, hand);
        println!("check_planar (realizable) = {}", check_planar(&cs, &hand));
        println!("regions F = {} (need n+1 = {})", count_regions(&d), n + 1);
        println!(
            "passing_handedness count = {}",
            passing_handedness(&cs).len()
        );
        return;
    }
    let nmax: i32 = std::env::args()
        .nth(1)
        .map(|s| s.parse().unwrap())
        .unwrap_or(5);
    // modes: arr (realizable arrangements), signs (crossings+signs),
    //        plane (crossings+signs+endpoints, region fan-out), sphere (crossings+signs)
    // optional: append "unique" to keep one orientation per diagram.
    let mode = std::env::args()
        .nth(2)
        .unwrap_or_else(|| "plane".to_string());
    let unique = std::env::args().any(|a| a == "unique" || a == "--unique");

    let mut arrangements: Vec<Vec<i32>> = Vec::new();
    for n in 1..=nmax {
        arrangements.extend(enumerate(n));
    }
    eprintln!(
        "mode={} unique={} | enumerated arrangements={}",
        mode,
        unique,
        arrangements.len()
    );

    let lines: Vec<String> = arrangements
        .par_iter()
        .flat_map(|c| {
            let cs: String = c
                .iter()
                .map(|x| x.to_string())
                .collect::<Vec<_>>()
                .join(" ");
            let mut out: Vec<String> = Vec::new();
            let passing = passing_handedness(c);
            if mode == "arr" {
                if !passing.is_empty() {
                    out.push(cs);
                }
                return out;
            }
            for h in passing {
                // --unique: keep only the lexicographically minimal orientation
                if unique && !is_unique_rep(c, &h) {
                    continue;
                }
                let ss = signs_str(&h);
                match mode.as_str() {
                    // sphere: emit each diagram once, no exterior fan-out (matches
                    // Knoto-ID generation without -p).
                    "signs" | "sphere" => out.push(format!("{}\t{}", cs, ss)),
                    "plane" => {
                        for arcs in region_arc_sets(c, &h) {
                            let ep: String = arcs
                                .iter()
                                .map(|x| x.to_string())
                                .collect::<Vec<_>>()
                                .join(" ");
                            out.push(format!("{}\t{}\t{}", cs, ss, ep));
                        }
                    }
                    _ => {}
                }
            }
            out
        })
        .collect();

    eprintln!("emitted {} lines", lines.len());
    let stdout = std::io::stdout();
    let mut w = std::io::BufWriter::new(stdout.lock());
    use std::io::Write;
    for l in &lines {
        writeln!(w, "{}", l).unwrap();
    }
}
