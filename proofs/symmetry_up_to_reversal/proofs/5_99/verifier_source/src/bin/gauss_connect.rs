//! Bounded bidirectional search for a replayable connection between two
//! extended Gauss codes. This is separate from classifier state and labels.

use knotoid::sphere::{self, Move as SphereMove};
use knotoid::{
    add_r1, add_r2, apply_r3, build_pd, change_sign, compare_gc, find_r3, mir_sym, mirror, regions,
    remove_r1, remove_r2, reverse_direction, search_r1, search_r2, sign_outside, GaussCode, Region,
};
use std::collections::{HashMap, HashSet, VecDeque};
use std::fs;
use std::path::PathBuf;
use std::sync::OnceLock;
static SEARCH_SEED: OnceLock<u64> = OnceLock::new();
fn search_seed() -> u64 {
    *SEARCH_SEED.get_or_init(|| 0)
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum Move {
    R1Remove(i32),
    R2Remove([i32; 4], [i32; 4]),
    R3(Vec<[i32; 2]>, Region),
    R1Add(i32, i32, i32),
    R2Add((i32, i32), (i32, i32), i32, i32),
}

fn from_sphere_move(movement: SphereMove, gc: &GaussCode) -> Move {
    match movement {
        SphereMove::RemoveR1(label) => Move::R1Remove(label),
        SphereMove::RemoveR2(site) => {
            let labels = site.map(|i| gc.crossings[i as usize]);
            Move::R2Remove(site, labels)
        }
        SphereMove::R3 { where_, triangle } => Move::R3(where_, triangle),
        SphereMove::AddR1 { arc, sign, over } => Move::R1Add(arc, sign, over),
        SphereMove::AddR2 { a, b, over, region } => Move::R2Add(a, b, over, region),
    }
}

fn to_sphere_move(movement: &Move) -> Option<SphereMove> {
    match movement {
        Move::R1Remove(label) => Some(SphereMove::RemoveR1(*label)),
        Move::R2Remove(site, _) => Some(SphereMove::RemoveR2(*site)),
        Move::R3(where_, triangle) => Some(SphereMove::R3 {
            where_: where_.clone(),
            triangle: triangle.clone(),
        }),
        Move::R1Add(arc, sign, over) => Some(SphereMove::AddR1 {
            arc: *arc,
            sign: *sign,
            over: *over,
        }),
        Move::R2Add(a, b, over, region) => Some(SphereMove::AddR2 {
            a: *a,
            b: *b,
            over: *over,
            region: *region,
        }),
    }
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Topology {
    Plane,
    Sphere,
    OrientedPlane,
    OrientedSphere,
}
impl Topology {
    fn is_sphere(self) -> bool {
        matches!(self, Self::Sphere | Self::OrientedSphere)
    }
    fn is_oriented(self) -> bool {
        matches!(self, Self::OrientedPlane | Self::OrientedSphere)
    }
    fn canonical(self, gc: &GaussCode) -> Result<GaussCode, String> {
        if self.is_sphere() {
            sphere::validate(gc)?;
            Ok(sphere::canonical(gc))
        } else {
            Ok(gc.clone())
        }
    }

    fn compare(self, a: &GaussCode, b: &GaussCode) -> i32 {
        if self.is_sphere() {
            sphere::compare(a, b)
        } else {
            compare_gc(a, b)
        }
    }

    fn images(self, gc: &GaussCode) -> Vec<(&'static str, GaussCode)> {
        if self.is_oriented() {
            vec![("identity", gc.clone())]
        } else if self.is_sphere() {
            sphere::symmetry_images(gc, true)
        } else {
            images(gc)
        }
    }

    fn orbit_key(self, gc: &GaussCode) -> GaussCode {
        self.images(gc)
            .into_iter()
            .map(|(_, g)| g)
            .reduce(|a, b| if self.compare(&b, &a) == 1 { b } else { a })
            .expect("symmetry orbit is nonempty")
    }
}
#[derive(Clone)]
struct Node {
    gc: GaussCode,
    parent: Option<usize>,
    movement: Option<Move>,
    depth: usize,
    cursor: usize,
    priority: u64,
}
#[derive(Clone)]
struct ChoiceBundle {
    moves: Vec<Move>,
    regs: Vec<Region>,
    outside: Region,
}
struct Front {
    nodes: Vec<Node>,
    seen: HashMap<GaussCode, usize>,
    queue: VecDeque<usize>,
    expanded: HashSet<usize>,
    stack: Vec<usize>,
    burst: usize,
    topology: Topology,
    target: Option<GaussCode>,
    target_window: bool,
    selections: usize,
    choice_cache: HashMap<usize, ChoiceBundle>,
    cache_lru: VecDeque<usize>,
}
impl Front {
    fn new(gc: GaussCode, topology: Topology) -> Self {
        Self::configured(gc, topology, None, false)
    }
    fn configured(
        gc: GaussCode,
        topology: Topology,
        target: Option<GaussCode>,
        target_window: bool,
    ) -> Self {
        let node = Node {
            gc: gc.clone(),
            parent: None,
            movement: None,
            depth: 0,
            cursor: 0,
            priority: target
                .as_ref()
                .map(|t| target_score(&gc, t, 0))
                .unwrap_or(0),
        };
        Self {
            nodes: vec![node],
            seen: HashMap::from([(topology.orbit_key(&gc), 0)]),
            queue: VecDeque::from([0]),
            expanded: HashSet::new(),
            stack: Vec::new(),
            burst: 0,
            topology,
            target,
            target_window,
            selections: 0,
            choice_cache: HashMap::new(),
            cache_lru: VecDeque::new(),
        }
    }
    fn choices_for(&mut self, id: usize, cap: usize) -> ChoiceBundle {
        if let Some(bundle) = self.choice_cache.get(&id).cloned() {
            if let Some(pos) = self.cache_lru.iter().position(|&x| x == id) {
                self.cache_lru.remove(pos);
            }
            self.cache_lru.push_back(id);
            return bundle;
        }
        let gc = self.nodes[id].gc.clone();
        let (moves, regs, outside) = choices(&gc, cap, self.topology);
        let bundle = ChoiceBundle {
            moves,
            regs,
            outside,
        };
        if self.choice_cache.len() >= 4096 {
            if let Some(old) = self.cache_lru.pop_front() {
                self.choice_cache.remove(&old);
            }
        }
        self.choice_cache.insert(id, bundle.clone());
        self.cache_lru.push_back(id);
        bundle
    }
    fn add(&mut self, gc: GaussCode, parent: usize, movement: Move) -> Option<usize> {
        let key = self.topology.orbit_key(&gc);
        if self.seen.contains_key(&key) {
            return None;
        }
        let id = self.nodes.len();
        let depth = self.nodes[parent].depth + 1;
        let priority = self
            .target
            .as_ref()
            .map(|t| target_score(&gc, t, depth))
            .unwrap_or(0);
        self.seen.insert(key, id);
        self.nodes.push(Node {
            gc,
            parent: Some(parent),
            movement: Some(movement),
            depth,
            cursor: 0,
            priority,
        });
        if self.target_window {
            self.queue.push_back(id);
        } else {
            self.stack.push(id);
        }
        Some(id)
    }
    // At most 64 successive continuations before revisiting the oldest
    // deferred branch. Each node appears in exactly one scheduling container.
    fn next_parent(&mut self) -> Option<usize> {
        if self.target_window {
            // Choose the best score in a bounded window; force the oldest
            // queued item every eighth selection to preserve fairness.
            self.selections += 1;
            if self.selections % 8 == 0 {
                return self.queue.pop_front();
            }
            let scan = self.queue.len().min(64);
            if scan == 0 {
                return None;
            }
            let best = self
                .queue
                .iter()
                .take(scan)
                .enumerate()
                .min_by_key(|(_, id)| self.nodes[**id].priority)
                .map(|(i, _)| i)
                .unwrap();
            return self.queue.remove(best);
        }
        if self.burst >= 64 || self.stack.is_empty() {
            while let Some(id) = self.stack.pop() {
                self.queue.push_back(id);
            }
            self.burst = 0;
            let id = self.queue.pop_front()?;
            self.burst += 1;
            Some(id)
        } else {
            self.burst += 1;
            self.stack.pop()
        }
    }
    fn pending(&self) -> bool {
        !self.queue.is_empty() || !self.stack.is_empty()
    }
    fn trace(&self, mut id: usize) -> Vec<(GaussCode, Move, GaussCode)> {
        let mut rev = Vec::new();
        while let Some(parent) = self.nodes[id].parent {
            rev.push((
                self.nodes[parent].gc.clone(),
                self.nodes[id].movement.clone().unwrap(),
                self.nodes[id].gc.clone(),
            ));
            id = parent;
        }
        rev.reverse();
        rev
    }
}

fn safe_r3(gc: &GaussCode, t: &Region) -> bool {
    if t.len() != 3
        || t.iter()
            .any(|(a, _)| *a <= 0 || *a >= gc.crossings.len() as i32)
    {
        return false;
    }
    let arcs: HashSet<i32> = t.iter().map(|x| x.0).collect();
    if arcs.len() != 3 || arcs == gc.endpoints.iter().copied().collect() {
        return false;
    }
    let visits: HashSet<i32> = t.iter().flat_map(|(a, _)| [a - 1, *a]).collect();
    if visits.len() != 6 {
        return false;
    }
    let labels: HashSet<i32> = t
        .iter()
        .map(|(a, _)| gc.crossings[*a as usize - 1].abs())
        .collect();
    if labels.len() != 3 {
        return false;
    }
    let mut degrees = HashMap::<i32, usize>::new();
    for position in visits {
        *degrees
            .entry(gc.crossings[position as usize].abs())
            .or_default() += 1;
    }
    if degrees.len() != 3 || degrees.values().any(|&d| d != 2) {
        return false;
    }
    let (mut pp, mut mm, mut mixed) = (false, false, false);
    for &(a, _) in t {
        let x = gc.crossings[a as usize - 1].signum();
        let y = gc.crossings[a as usize].signum();
        if x == 1 && y == 1 {
            pp = true
        } else if x == -1 && y == -1 {
            mm = true
        } else {
            mixed = true
        }
    }
    pp && mm && mixed
}
// Generate move descriptions, applying only the selected moves. In particular,
// a single expansion no longer materializes every crossing-adding child.
fn choices(gc: &GaussCode, cap: usize, topology: Topology) -> (Vec<Move>, Vec<Region>, Region) {
    if topology.is_sphere() {
        return (
            sphere_choices_for_seed(gc, cap, search_seed()),
            Vec::new(),
            Vec::new(),
        );
    }
    let regs = regions(&build_pd(gc));
    let out = sign_outside(gc, &regs);
    let r1 = search_r1(gc, &regs);
    let r2 = search_r2(gc, &r1, &regs);
    let mut moves: Vec<Move> = r1.into_iter().map(Move::R1Remove).collect();
    for x in r2 {
        moves.push(Move::R2Remove(x, x.map(|i| gc.crossings[i as usize])));
    }
    let (r3, tri) = find_r3(gc, &regs);
    for (w, t) in r3.into_iter().zip(tri) {
        if safe_r3(gc, &t) {
            moves.push(Move::R3(w, t));
        }
    }
    let n = gc.signs.len();
    if n < cap {
        for arc in 0..gc.crossings.len() as i32 + 1 {
            for sign in [-1, 1] {
                for over in [0, 1] {
                    moves.push(Move::R1Add(arc, sign, over));
                }
            }
        }
    }
    if n.saturating_add(2) <= cap {
        for reg in &regs {
            for i in 0..reg.len() {
                for j in i + 1..reg.len() {
                    let (a, b) = (reg[i], reg[j]);
                    if a != b {
                        for over in [0, 1] {
                            for side in [0, 1] {
                                moves.push(Move::R2Add(a, b, over, side));
                            }
                        }
                    }
                }
            }
        }
    }
    // Fixed, reproducible tie-breaking diversifies move sites. Reductions and
    // RIII come first, but insertions are deferred, never prohibited.
    let seed = stable_hash(enc(gc).as_bytes(), 0xcbf29ce484222325 ^ search_seed());
    moves.sort_by_cached_key(|m| {
        let rank = match m {
            Move::R2Remove(..) => 0,
            Move::R1Remove(..) => 1,
            Move::R3(..) => 2,
            _ => {
                if insertion_enables_r3(gc, m, &regs, &out) {
                    3
                } else {
                    4
                }
            }
        };
        (rank, stable_hash(move_enc(m).as_bytes(), seed), move_enc(m))
    });
    (moves, regs, out)
}

// Linear-time ordering hint only. It never removes or rejects a move.
fn target_score(gc: &GaussCode, target: &GaussCode, depth: usize) -> u64 {
    let mut score = 16 * gc.signs.len().abs_diff(target.signs.len()) as u64;
    score += gc
        .crossings
        .iter()
        .zip(&target.crossings)
        .filter(|(a, b)| a.signum() != b.signum())
        .count() as u64;
    score += gc
        .signs
        .iter()
        .zip(&target.signs)
        .filter(|(a, b)| a != b)
        .count() as u64;
    score += gc
        .endpoints
        .iter()
        .zip(&target.endpoints)
        .filter(|(a, b)| a != b)
        .count() as u64;
    score += gc.crossings.len().abs_diff(target.crossings.len()) as u64;
    score + (depth / 4) as u64
}

fn sphere_choices_for_seed(gc: &GaussCode, cap: usize, seed: u64) -> Vec<Move> {
    let mut moves = sphere::enumerate_moves(gc, cap)
        .into_iter()
        .map(|movement| from_sphere_move(movement, gc))
        .collect::<Vec<_>>();
    let hash_seed = stable_hash(enc(gc).as_bytes(), 0xcbf29ce484222325 ^ seed);
    moves.sort_by_cached_key(|movement| {
        let rank = match movement {
            Move::R2Remove(..) => 0,
            Move::R1Remove(..) => 1,
            Move::R3(..) => 2,
            Move::R1Add(..) | Move::R2Add(..) if sphere_insertion_enables_r3(gc, movement) => 3,
            _ => 4,
        };
        (
            rank,
            stable_hash(move_enc(movement).as_bytes(), hash_seed),
            move_enc(movement),
        )
    });
    moves
}

fn sphere_insertion_enables_r3(gc: &GaussCode, movement: &Move) -> bool {
    let (arc, count) = match movement {
        Move::R1Add(arc, _, _) => (*arc, 1),
        Move::R2Add(a, b, _, _) => (a.0.min(b.0), 2),
        _ => return false,
    };
    if arc < 0 || arc as usize > gc.crossings.len() {
        return false;
    }
    let first = gc.crossings[..arc as usize]
        .iter()
        .map(|x| x.abs())
        .collect::<HashSet<_>>()
        .len() as i32
        + 1;
    let Some(sphere_move) = to_sphere_move(movement) else {
        return false;
    };
    let child = sphere::apply_move(gc, &sphere_move);
    sphere::enumerate_moves(&child, child.crossings.len() / 2)
        .into_iter()
        .any(|candidate| match candidate {
            SphereMove::R3 { triangle, .. } => triangle.iter().any(|(arc, _)| {
                let n = child.crossings.len();
                if n == 0 || *arc < 0 || *arc as usize > n {
                    return false;
                }
                let previous = if *arc == 0 { n - 1 } else { *arc as usize - 1 };
                let label = child.crossings[previous].abs();
                label >= first && label < first + count
            }),
            _ => false,
        })
}
// Prefer insertions with an immediate RIII continuation involving a new
// crossing. This changes scheduling only: every other move stays available.
fn insertion_enables_r3(gc: &GaussCode, m: &Move, regs: &[Region], out: &Region) -> bool {
    let (arc, count) = match m {
        Move::R1Add(a, _, _) => (*a, 1),
        Move::R2Add(a, b, _, _) => (a.0.min(b.0), 2),
        _ => return false,
    };
    let first = gc.crossings[..arc as usize]
        .iter()
        .map(|x| x.abs())
        .collect::<HashSet<_>>()
        .len() as i32
        + 1;
    let child = apply_choice(gc, m, regs, out, Topology::Plane);
    let child_regs = regions(&build_pd(&child));
    let (_, triangles) = find_r3(&child, &child_regs);
    triangles.iter().any(|t| {
        safe_r3(&child, t)
            && t.iter().any(|(a, _)| {
                let label = child.crossings[*a as usize - 1].abs();
                label >= first && label < first + count
            })
    })
}
fn stable_hash(bytes: &[u8], mut h: u64) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x100000001b3);
    }
    h
}
fn apply_choice(
    gc: &GaussCode,
    m: &Move,
    regs: &[Region],
    out: &Region,
    topology: Topology,
) -> GaussCode {
    if topology.is_sphere() {
        let movement = to_sphere_move(m).expect("all spherical search moves have a sphere form");
        return sphere::apply_move(gc, &movement);
    }
    match m {
        Move::R1Remove(x) => remove_r1(gc, *x),
        Move::R2Remove(x, _) => remove_r2(gc, x, regs, out),
        Move::R3(w, t) => apply_r3(gc, w, t, regs),
        Move::R1Add(a, s, o) => add_r1(gc, regs, (*a, 1), *s, *o),
        Move::R2Add(a, b, o, r) => add_r2(gc, out, a.0, a.1, b.0, b.1, *o, *r),
    }
}
// Canonical keys are used only for membership. Nodes retain the actual code
// reached by the recorded R move, so no unrecorded symmetry enters a trace.
fn orbit_key(gc: &GaussCode, topology: Topology) -> GaussCode {
    topology.orbit_key(gc)
}

fn images(gc: &GaussCode) -> Vec<(&'static str, GaussCode)> {
    let m = mirror(gc);
    let r = reverse_direction(gc);
    let s = change_sign(gc);
    let ms = mir_sym(gc);
    vec![
        ("identity", gc.clone()),
        ("mirror", m.clone()),
        ("reverse", r.clone()),
        ("reverse_mirror", reverse_direction(&m)),
        ("change_sign", s.clone()),
        ("reverse_change_sign", reverse_direction(&s)),
        ("mir_sym", ms.clone()),
        ("reverse_mir_sym", reverse_direction(&ms)),
    ]
}
fn code_for(s: &str, topology: Topology) -> Result<GaussCode, String> {
    if !topology.is_sphere() {
        return code(s);
    }
    let p: Vec<_> = s.split('|').collect();
    if p.len() != 3 {
        return Err("GC must be crossings|signs|auxiliary_arcs".into());
    }
    let ints = |field: &str| -> Result<Vec<i32>, String> {
        field
            .split(|c: char| c == ',' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(|x| x.parse().map_err(|_| format!("invalid integer {x}")))
            .collect()
    };
    let crossings = ints(p[0])?;
    let signs = p[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err(format!("invalid sign {c}")),
        })
        .collect::<Result<Vec<_>, _>>()?;
    // Validate the legacy transport field syntactically, then discard it:
    // it is not part of the spherical diagram.
    let _ = ints(p[2])?;
    let gc = GaussCode {
        crossings,
        signs,
        endpoints: Vec::new(),
    };
    sphere::validate(&gc)?;
    Ok(sphere::canonical(&gc))
}

fn strict_code(s: &str, topology: Topology) -> Result<GaussCode, String> {
    let gc = code_for(s, topology)?;
    if topology.is_sphere() && enc(&gc) != s {
        return Err("spherical certificate codes must be canonical".into());
    }
    Ok(gc)
}

fn code(s: &str) -> Result<GaussCode, String> {
    let p: Vec<_> = s.split('|').collect();
    if p.len() != 3 {
        return Err("GC must be crossings|signs|exterior_arcs".into());
    }
    let ints = |field: &str| -> Result<Vec<i32>, String> {
        field
            .split(|c: char| c == ',' || c.is_whitespace())
            .filter(|x| !x.is_empty())
            .map(|x| x.parse().map_err(|_| format!("invalid integer {x}")))
            .collect()
    };
    let crossings = ints(p[0])?;
    let mut signs = Vec::new();
    for c in p[1].chars() {
        match c {
            '+' => signs.push(1),
            '-' => signs.push(-1),
            _ => return Err(format!("invalid sign {c}")),
        }
    }
    let endpoints = ints(p[2])?;
    let n = signs.len();
    if crossings.len() != 2 * n || endpoints.is_empty() {
        return Err("invalid GC dimensions".into());
    }
    let mut seen = vec![[false; 2]; n + 1];
    let mut opened = HashSet::new();
    let mut next = 1usize;
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(x > 0)] {
            return Err("crossing labels must occur exactly once over and under".into());
        }
        seen[label][usize::from(x > 0)] = true;
        if opened.insert(label) {
            if label != next {
                return Err("crossing labels must follow first appearance order".into());
            }
            next += 1
        }
    }
    if seen.iter().skip(1).any(|v| !v[0] || !v[1]) {
        return Err("crossing labels incomplete".into());
    }
    if endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n)
        || endpoints.iter().copied().collect::<HashSet<_>>().len() != endpoints.len()
    {
        return Err("invalid exterior arcs".into());
    }
    if n == 0 && endpoints != [0] {
        return Err("empty diagram must have exterior [0]".into());
    }
    let g = GaussCode {
        crossings,
        signs,
        endpoints,
    };
    let regs = regions(&build_pd(&g));
    let matches = regs
        .iter()
        .filter(|r| {
            r.iter().map(|x| x.0).collect::<HashSet<_>>() == g.endpoints.iter().copied().collect()
        })
        .count();
    if n > 0 && (regs.len() != n + 1 || matches != 1 || sign_outside(&g, &regs).is_empty()) {
        return Err("exterior is not a unique traced face".into());
    }
    Ok(g)
}
fn enc(g: &GaussCode) -> String {
    format!(
        "{}|{}|{}",
        g.crossings
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(","),
        g.signs
            .iter()
            .map(|s| if *s > 0 { "+" } else { "-" })
            .collect::<String>(),
        g.endpoints
            .iter()
            .map(ToString::to_string)
            .collect::<Vec<_>>()
            .join(",")
    )
}
fn transform(name: &str, g: &GaussCode, topology: Topology) -> Option<GaussCode> {
    topology
        .images(g)
        .into_iter()
        .find(|(n, _)| *n == name)
        .map(|x| x.1)
}
fn move_enc(m: &Move) -> String {
    match m {
        Move::R1Remove(a) => format!("r1-:{a}"),
        Move::R2Remove(s, l) => format!(
            "r2-:{}:{}",
            s.iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(","),
            l.iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(",")
        ),
        Move::R3(w, t) => format!(
            "r3:{}:{}",
            w.iter()
                .map(|x| format!("{},{}", x[0], x[1]))
                .collect::<Vec<_>>()
                .join(";"),
            t.iter()
                .map(|x| format!("{},{}", x.0, x.1))
                .collect::<Vec<_>>()
                .join(";")
        ),
        Move::R1Add(a, s, o) => format!("r1+:{a}:{s}:{o}"),
        Move::R2Add(a, b, o, r) => format!("r2+:{},{}:{},{}:{o}:{r}", a.0, a.1, b.0, b.1),
    }
}
fn replay(
    g: &GaussCode,
    expected: &GaussCode,
    path: &[(GaussCode, Move, GaussCode)],
    topology: Topology,
) -> bool {
    if topology.is_sphere() {
        let (Ok(start), Ok(end)) = (topology.canonical(g), topology.canonical(expected)) else {
            return false;
        };
        if start != *g || end != *expected {
            return false;
        }
        let mut cur = g.clone();
        for (before, movement, after) in path {
            let (Ok(canonical_before), Ok(canonical_after)) =
                (topology.canonical(before), topology.canonical(after))
            else {
                return false;
            };
            if &cur != before || canonical_before != *before || canonical_after != *after {
                return false;
            }
            let Some(sphere_move) = to_sphere_move(movement) else {
                return false;
            };
            if let Move::R2Remove(site, labels) = movement {
                if site
                    .iter()
                    .any(|&i| i < 0 || i as usize >= cur.crossings.len())
                    || site.map(|i| cur.crossings[i as usize]) != *labels
                {
                    return false;
                }
            }
            let cap = (cur.crossings.len() / 2).max(after.crossings.len() / 2);
            if !sphere::enumerate_moves(&cur, cap).contains(&sphere_move) {
                return false;
            }
            let next = sphere::apply_move(&cur, &sphere_move);
            if next != *after {
                return false;
            }
            cur = next;
        }
        return cur == *expected;
    }
    let mut cur = g.clone();
    for (before, m, after) in path {
        if &cur != before {
            return false;
        }
        let regs = regions(&build_pd(&cur));
        let out = sign_outside(&cur, &regs);
        let next = match m {
            Move::R1Remove(a) => {
                if search_r1(&cur, &regs).contains(a) {
                    Some(remove_r1(&cur, *a))
                } else {
                    None
                }
            }
            Move::R2Remove(s, l) => {
                if search_r2(&cur, &search_r1(&cur, &regs), &regs).contains(s)
                    && s.map(|i| cur.crossings[i as usize]) == *l
                {
                    Some(remove_r2(&cur, s, &regs, &out))
                } else {
                    None
                }
            }
            Move::R3(w, t) => {
                let (ww, tt) = find_r3(&cur, &regs);
                if safe_r3(&cur, t) && ww.iter().zip(tt).any(|(a, b)| a == w && b == *t) {
                    Some(apply_r3(&cur, w, t, &regs))
                } else {
                    None
                }
            }
            Move::R1Add(a, s, o) => {
                if *a >= 0
                    && *a <= cur.crossings.len() as i32
                    && [-1, 1].contains(s)
                    && [0, 1].contains(o)
                {
                    Some(add_r1(&cur, &regs, (*a, 1), *s, *o))
                } else {
                    None
                }
            }
            Move::R2Add(a, b, o, r) => {
                let pair = regs.iter().any(|reg| {
                    (0..reg.len()).any(|i| {
                        (i + 1..reg.len()).any(|j| {
                            (reg[i] == *a && reg[j] == *b) || (reg[i] == *b && reg[j] == *a)
                        })
                    })
                });
                if pair && a != b && [0, 1].contains(o) && [0, 1].contains(r) {
                    Some(add_r2(&cur, &out, a.0, a.1, b.0, b.1, *o, *r))
                } else {
                    None
                }
            }
        };
        match next {
            Some(x) if &x == after => cur = x,
            _ => return false,
        }
    }
    &cur == expected
}

fn intersect(a: &Front, b: &Front) -> Option<(usize, usize, &'static str)> {
    for ia in 0..a.nodes.len() {
        if let Some((_, ib, g)) = meet_added(0, ia, a, b) {
            return Some((ia, ib, g));
        }
    }
    None
}
fn meet_added(
    side: usize,
    id: usize,
    a: &Front,
    b: &Front,
) -> Option<(usize, usize, &'static str)> {
    if a.topology != b.topology {
        return None;
    }
    let topology = a.topology;
    let (i, j) = if side == 0 {
        (id, *b.seen.get(&orbit_key(&a.nodes[id].gc, topology))?)
    } else {
        (*a.seen.get(&orbit_key(&b.nodes[id].gc, topology))?, id)
    };
    // Even after an orbit-key match, require the exact named transformation
    // between the two stored diagrams; the certificate records this equality.
    topology
        .images(&b.nodes[j].gc)
        .into_iter()
        .find(|(_, g)| *g == a.nodes[i].gc)
        .map(|(g, _)| (i, j, g))
}

fn write_connection(
    id: &str,
    source: &GaussCode,
    target: &GaussCode,
    fronts: &(Front, Front),
    out: &PathBuf,
) -> Result<(), String> {
    let topology = fronts.0.topology;
    if fronts.1.topology != topology {
        return Err("frontier topology mismatch".into());
    }
    let (i, j, g) = intersect(&fronts.0, &fronts.1).ok_or("no intersection")?;
    let left = fronts.0.trace(i);
    let right = fronts.1.trace(j);
    let l = fronts.0.nodes[i].gc.clone();
    let r = fronts.1.nodes[j].gc.clone();
    let gi = transform(g, &r, topology).ok_or("unknown symmetry")?;
    if !replay(source, &l, &left, topology) || !replay(target, &r, &right, topology) || gi != l {
        return Err("internal certificate replay/intersection failed".into());
    }
    let header = match topology {
        Topology::Plane => format!(
            "connected\t{id}\t{g}\t{}\t{}\t{}\n",
            enc(&l),
            enc(&r),
            left.len() + right.len()
        ),
        Topology::Sphere => format!(
            "connected-sphere-v1\t{id}\t{g}\t{}\t{}\t{}\tsphere-v1\n",
            enc(&l),
            enc(&r),
            left.len() + right.len()
        ),
        Topology::OrientedPlane => format!(
            "connected-planar-oriented-v1\t{id}\tidentity\t{}\t{}\t{}\toriented-identity-v1\n",
            enc(&l), enc(&r), left.len() + right.len()
        ),
        Topology::OrientedSphere => format!(
            "connected-sphere-oriented-v1\t{id}\tidentity\t{}\t{}\t{}\tsphere-v1-oriented-identity-v1\n",
            enc(&l), enc(&r), left.len() + right.len()
        ),
    };
    let mut s = header;
    for (side, path) in [("L", left), ("R", right)] {
        for (n, (before, m, after)) in path.iter().enumerate() {
            s.push_str(&format!(
                "step\t{side}\t{n}\t{}\t{}\t{}\n",
                enc(before),
                move_enc(m),
                enc(after)
            ));
        }
    }
    s.push_str(&format!("transform\t{g}\t{}\n", enc(&gi)));
    fs::write(out, s).map_err(|e| e.to_string())
}
fn verify_cli(a: &[String], topology: Topology) -> Result<(), String> {
    if a.len() != 3 {
        return Err(
            "usage: gauss_connect --verify [--sphere] [--oriented] MANIFEST JOB_ID CERTIFICATE"
                .into(),
        );
    }
    let manifest = fs::read_to_string(&a[0]).map_err(|e| e.to_string())?;
    let row = manifest
        .lines()
        .find(|x| x.split('\t').next() == Some(a[1].as_str()))
        .ok_or("job id missing from manifest")?;
    let mf: Vec<_> = row.split('\t').collect();
    if mf.len() != 3 {
        return Err("manifest row must have three fields".into());
    }
    let source = code_for(mf[1], topology)?;
    let target = code_for(mf[2], topology)?;
    let cert = fs::read_to_string(&a[2]).map_err(|e| e.to_string())?;
    let mut lines = cert.lines();
    let h: Vec<_> = lines
        .next()
        .ok_or("empty certificate")?
        .split('\t')
        .collect();
    let header_ok = match topology {
        Topology::Plane => h.len() == 6 && h[0] == "connected" && h[1] == a[1],
        Topology::Sphere => {
            h.len() == 7 && h[0] == "connected-sphere-v1" && h[1] == a[1] && h[6] == "sphere-v1"
        }
        Topology::OrientedPlane => {
            h.len() == 7
                && h[0] == "connected-planar-oriented-v1"
                && h[1] == a[1]
                && h[2] == "identity"
                && h[6] == "oriented-identity-v1"
        }
        Topology::OrientedSphere => {
            h.len() == 7
                && h[0] == "connected-sphere-oriented-v1"
                && h[1] == a[1]
                && h[2] == "identity"
                && h[6] == "sphere-v1-oriented-identity-v1"
        }
    };
    if !header_ok {
        return Err("certificate header/job mismatch".into());
    }
    let transform_name = h[2];
    let left = strict_code(h[3], topology)?;
    let right = strict_code(h[4], topology)?;
    let count: usize = h[5].parse().map_err(|_| "invalid declared step count")?;
    let mut lp = Vec::new();
    let mut rp = Vec::new();
    let mut transform_line = None;
    for line in lines {
        let f: Vec<_> = line.split('\t').collect();
        match f.first().copied().unwrap_or("") {
            "step" => {
                if f.len() != 6 {
                    return Err("malformed certificate step".into());
                }
                let ix: usize = f[2].parse().map_err(|_| "invalid step index")?;
                let step = (
                    strict_code(f[3], topology)?,
                    parse_move(f[4])?.ok_or("missing move")?,
                    strict_code(f[5], topology)?,
                );
                let p = match f[1] {
                    "L" => &mut lp,
                    "R" => &mut rp,
                    _ => return Err("unknown trace side".into()),
                };
                if ix != p.len() {
                    return Err("nonconsecutive step index".into());
                }
                p.push(step)
            }
            "transform" => {
                if transform_line.is_some() || f.len() != 3 {
                    return Err("malformed/duplicate transform row".into());
                }
                transform_line = Some((f[1], strict_code(f[2], topology)?))
            }
            _ => return Err("unknown certificate row".into()),
        }
    }
    if lp.len() + rp.len() != count {
        return Err("declared move count mismatch".into());
    }
    if !replay(&source, &left, &lp, topology) || !replay(&target, &right, &rp, topology) {
        return Err("forward trace replay or exact endpoint check failed".into());
    }
    let actual =
        transform(transform_name, &right, topology).ok_or("unknown permitted transform")?;
    if actual != left {
        return Err("named transform does not map right terminal to left terminal".into());
    }
    if transform_line != Some((transform_name, actual)) {
        return Err("transform certificate terminal mismatch".into());
    }
    match topology {
        Topology::Plane => println!("verified\t{}\t{}\t{}", a[1], transform_name, count),
        Topology::Sphere => println!(
            "verified-sphere-v1\t{}\t{}\t{}",
            a[1], transform_name, count
        ),
        Topology::OrientedPlane => println!("verified-oriented-v1\t{}\tidentity\t{}", a[1], count),
        Topology::OrientedSphere => {
            println!("verified-sphere-oriented-v1\t{}\tidentity\t{}", a[1], count)
        }
    }
    Ok(())
}
fn main_run() -> Result<(), String> {
    let raw: Vec<String> = std::env::args().skip(1).collect();
    let sphere_mode = raw.iter().any(|x| x == "--sphere");
    let oriented_mode = raw.iter().any(|x| x == "--oriented");
    let target_window = raw.iter().any(|x| x == "--scheduler=target-window");
    let topology = match (sphere_mode, oriented_mode) {
        (false, false) => Topology::Plane,
        (true, false) => Topology::Sphere,
        (false, true) => Topology::OrientedPlane,
        (true, true) => Topology::OrientedSphere,
    };
    let mut a = Vec::new();
    let mut stop_file: Option<PathBuf> = None;
    let mut i = 0;
    while i < raw.len() {
        match raw[i].as_str() {
            "--sphere" | "--oriented" | "--scheduler=target-window" => i += 1,
            "--stop-file" => {
                stop_file = Some(PathBuf::from(
                    raw.get(i + 1).ok_or("missing --stop-file path")?,
                ));
                i += 2;
            }
            _ => {
                a.push(raw[i].clone());
                i += 1;
            }
        }
    }
    if a.first().is_some_and(|x| x == "--verify") {
        return verify_cli(&a[1..], topology);
    }
    let seed = if let Some(i) = a.iter().position(|x| x == "--seed") {
        a.get(i + 1)
            .ok_or("missing seed")?
            .parse::<u64>()
            .map_err(|_| "invalid seed")?
    } else {
        0
    };
    SEARCH_SEED
        .set(seed)
        .map_err(|_| "seed already initialized")?;
    if a.len() < 6 {
        return Err("usage: gauss_connect [--sphere] [--oriented] MANIFEST JOB_ID MAX_CROSSINGS MAX_STATES CHECKPOINT OUTPUT [--resume] [--seed U64]".into());
    }
    let (manifest, id, max_cross, limit, cp, out) = (
        PathBuf::from(&a[0]),
        &a[1],
        a[2].parse::<usize>().map_err(|_| "bad max crossings")?,
        a[3].parse::<usize>().map_err(|_| "bad state limit")?,
        PathBuf::from(&a[4]),
        PathBuf::from(&a[5]),
    );
    let resume = a.iter().any(|x| x == "--resume");
    let line = fs::read_to_string(&manifest)
        .map_err(|e| e.to_string())?
        .lines()
        .find(|l| l.split('\t').next() == Some(id))
        .ok_or("job id absent from manifest")?
        .to_string();
    let f: Vec<_> = line.split('\t').collect();
    if f.len() != 3 {
        return Err(
            "manifest rows are id<TAB>source_gc<TAB>target_gc; GC=visits|signs|exterior".into(),
        );
    }
    let source = code_for(f[1], topology)?;
    let target = code_for(f[2], topology)?;
    if !resume && cp.exists() {
        return Err("checkpoint exists; pass --resume or choose a new checkpoint".into());
    }
    let (left, right, saved_cap, saved_limit, mut turn) = if resume {
        load_state_mode(&cp, id, &source, &target, topology, target_window)?
    } else {
        (
            Front::configured(
                source.clone(),
                topology,
                Some(target.clone()),
                target_window,
            ),
            Front::configured(
                target.clone(),
                topology,
                Some(source.clone()),
                target_window,
            ),
            max_cross,
            0,
            0,
        )
    };
    let mut fronts = (left, right);
    if max_cross < source.signs.len().max(target.signs.len()) || max_cross > 14 {
        return Err("MAX_CROSSINGS must cover both inputs and be at most 14".into());
    }
    if limit < 2 {
        return Err("state budget must be at least two".into());
    }
    if resume && max_cross < saved_cap {
        return Err("cannot resume at a lower crossing cap".into());
    }
    if resume && limit < saved_limit {
        return Err("cannot resume with a lower state budget".into());
    }
    if resume && max_cross > saved_cap {
        for front in [&mut fronts.0, &mut fronts.1] {
            front.queue = (0..front.nodes.len()).collect();
            front.stack.clear();
            front.expanded.clear();
            front.burst = 0;
            for node in &mut front.nodes {
                node.cursor = 0;
            }
        }
    }
    let mut state_count = fronts.0.nodes.len() + fronts.1.nodes.len();
    let mut last_saved = state_count;
    if intersect(&fronts.0, &fronts.1).is_some() {
        return write_connection(id, &source, &target, &fronts, &out);
    }
    loop {
        let status = if state_count >= limit {
            Some("state_budget")
        } else if !fronts.0.pending() && !fronts.1.pending() {
            Some("cap_exhausted")
        } else {
            None
        };
        if let Some(status) = status {
            save_state(
                &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn, topology,
            )?;
            fs::write(
                &out,
                format!("{status}\t{id}\t{state_count}\t{max_cross}\n"),
            )
            .map_err(|e| e.to_string())?;
            return Ok(());
        }
        if stop_file.as_ref().is_some_and(|p| p.exists()) {
            save_state(
                &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn, topology,
            )?;
            fs::write(
                &out,
                format!("time_budget\t{id}\t{state_count}\t{max_cross}\n"),
            )
            .map_err(|e| e.to_string())?;
            return Ok(());
        }
        let side = if !fronts.0.pending() {
            1
        } else if !fronts.1.pending() {
            0
        } else {
            turn
        };
        turn = 1 - side;
        let front = if side == 0 {
            &mut fronts.0
        } else {
            &mut fronts.1
        };
        let parent = front.next_parent().ok_or("missing scheduled parent")?;
        let gc = front.nodes[parent].gc.clone();
        let bundle = front.choices_for(parent, max_cross);
        if front.nodes[parent].cursor > bundle.moves.len() {
            return Err("checkpoint move cursor exceeds available choices".into());
        }
        let mut added = None;
        while front.nodes[parent].cursor < bundle.moves.len() {
            let mv = bundle.moves[front.nodes[parent].cursor].clone();
            front.nodes[parent].cursor += 1;
            let next = apply_choice(&gc, &mv, &bundle.regs, &bundle.outside, topology);
            if let Some(id) = front.add(next, parent, mv) {
                added = Some(id);
                state_count += 1;
                break; // Follow this continuation before materializing alternatives.
            }
        }
        if front.nodes[parent].cursor < bundle.moves.len() {
            front.queue.push_back(parent);
        } else {
            front.expanded.insert(parent);
        }
        if let Some(id) = added {
            if meet_added(side, id, &fronts.0, &fronts.1).is_some() {
                return write_connection(&a[1], &source, &target, &fronts, &out);
            }
        }
        if state_count - last_saved >= (state_count / 20).max(10000) {
            save_state(
                &cp, id, &source, &target, max_cross, limit, &fronts.0, &fronts.1, turn, topology,
            )?;
            last_saved = state_count;
            let depth = fronts
                .0
                .nodes
                .iter()
                .chain(&fronts.1.nodes)
                .map(|n| n.depth)
                .max()
                .unwrap();
            eprintln!("progress\t{id}\tstates={state_count}\tmax_depth={depth}\tfully_expanded={}\tcap={max_cross}",
                fronts.0.expanded.len()+fronts.1.expanded.len());
        }
    }
}

fn save_state(
    path: &PathBuf,
    id: &str,
    s: &GaussCode,
    t: &GaussCode,
    cap: usize,
    budget: usize,
    a: &Front,
    b: &Front,
    turn: usize,
    topology: Topology,
) -> Result<(), String> {
    if a.topology != topology || b.topology != topology {
        return Err("checkpoint topology does not match search".into());
    }
    let (magic, version) = match topology {
        Topology::Plane => ("GCS5", format!("all8-depth64-r3-seed{}", search_seed())),
        Topology::Sphere => (
            "GCS6",
            format!("sphere-v1-all8-depth64-r3-seed{}", search_seed()),
        ),
        Topology::OrientedPlane => (
            "GCS7",
            format!(
                "oriented-identity-v1-depth64-r3-seed{}{}",
                search_seed(),
                if a.target_window {
                    "-target-window-v1"
                } else {
                    ""
                }
            ),
        ),
        Topology::OrientedSphere => (
            "GCS8",
            format!(
                "sphere-v1-oriented-identity-v1-depth64-r3-seed{}{}",
                search_seed(),
                if a.target_window {
                    "-target-window-v1"
                } else {
                    ""
                }
            ),
        ),
    };
    let mut o = format!(
        "{magic}\t{version}\t{id}\t{cap}\t{budget}\t{}\t{}\t{turn}\n",
        enc(s),
        enc(t)
    );
    for (side, f) in [("L", a), ("R", b)] {
        for (i, n) in f.nodes.iter().enumerate() {
            o.push_str(&format!(
                "N\t{side}\t{i}\t{}\t{}\t{}\t{}\t{}\n",
                n.parent
                    .map(|x| x.to_string())
                    .unwrap_or_else(|| "-".into()),
                n.depth,
                n.movement
                    .as_ref()
                    .map(move_enc)
                    .unwrap_or_else(|| "-".into()),
                enc(&n.gc),
                n.cursor
            ));
        }
        o.push_str(&format!("B\t{side}\t{}\n", f.burst));
        o.push_str(&format!("T\t{side}\t{}\n", f.selections));
        for x in &f.stack {
            o.push_str(&format!("S\t{side}\t{x}\n"));
        }
        for q in &f.queue {
            o.push_str(&format!("Q\t{side}\t{q}\n"));
        }
        for x in &f.expanded {
            o.push_str(&format!("E\t{side}\t{x}\n"));
        }
    }
    let tmp = path.with_extension("tmp");
    fs::write(&tmp, o).map_err(|e| e.to_string())?;
    fs::rename(tmp, path).map_err(|e| e.to_string())
}
fn arr4(s: &str) -> Result<[i32; 4], String> {
    let v: Vec<i32> = s
        .split(',')
        .map(|x| x.parse().map_err(|_| "invalid move integer".to_string()))
        .collect::<Result<_, _>>()?;
    v.try_into().map_err(|_| "invalid move tuple length".into())
}
fn pair(s: &str) -> Result<(i32, i32), String> {
    let v = arr4(&format!("{},0,0", s))?;
    Ok((v[0], v[1]))
}
fn field<'a>(p: &'a [&str], i: usize) -> Result<&'a str, String> {
    p.get(i)
        .copied()
        .ok_or_else(|| "truncated move record".into())
}
fn parse_move(s: &str) -> Result<Option<Move>, String> {
    if s == "-" {
        return Ok(None);
    }
    let p: Vec<_> = s.split(':').collect();
    let m = match p.first().copied().unwrap_or("") {
        "r1-" => Move::R1Remove(field(&p, 1)?.parse().map_err(|_| "bad r1 label")?),
        "r2-" => Move::R2Remove(arr4(field(&p, 1)?)?, arr4(field(&p, 2)?)?),
        "r1+" => Move::R1Add(
            field(&p, 1)?.parse().map_err(|_| "bad arc")?,
            field(&p, 2)?.parse().map_err(|_| "bad sign")?,
            field(&p, 3)?.parse().map_err(|_| "bad over")?,
        ),
        "r2+" => Move::R2Add(
            pair(field(&p, 1)?)?,
            pair(field(&p, 2)?)?,
            field(&p, 3)?.parse().map_err(|_| "bad over")?,
            field(&p, 4)?.parse().map_err(|_| "bad side")?,
        ),
        "r3" => {
            let w = field(&p, 1)?
                .split(';')
                .map(|x| {
                    let a = arr4(&format!("{},0,0", x))?;
                    Ok::<[i32; 2], String>([a[0], a[1]])
                })
                .collect::<Result<Vec<_>, _>>()?;
            let t = field(&p, 2)?
                .split(';')
                .map(|x| {
                    let a = arr4(&format!("{},0,0", x))?;
                    Ok::<(i32, i32), String>((a[0], a[1]))
                })
                .collect::<Result<Vec<_>, _>>()?;
            Move::R3(w, t)
        }
        _ => return Err("unknown checkpoint move".into()),
    };
    Ok(Some(m))
}
fn load_state(
    p: &PathBuf,
    id: &str,
    s: &GaussCode,
    t: &GaussCode,
    topology: Topology,
) -> Result<(Front, Front, usize, usize, usize), String> {
    load_state_mode(p, id, s, t, topology, false)
}
fn load_state_mode(
    p: &PathBuf,
    id: &str,
    s: &GaussCode,
    t: &GaussCode,
    topology: Topology,
    target_window: bool,
) -> Result<(Front, Front, usize, usize, usize), String> {
    let raw = fs::read_to_string(p).map_err(|e| format!("checkpoint read: {e}"))?;
    let mut lines = raw.lines();
    let h: Vec<_> = lines
        .next()
        .ok_or("empty checkpoint")?
        .split('\t')
        .collect();
    if h.len() != 8 {
        return Err("checkpoint schema mismatch".into());
    }
    let expected = match topology {
        Topology::Plane => ("GCS5", format!("all8-depth64-r3-seed{}", search_seed())),
        Topology::Sphere => (
            "GCS6",
            format!("sphere-v1-all8-depth64-r3-seed{}", search_seed()),
        ),
        Topology::OrientedPlane => (
            "GCS7",
            format!(
                "oriented-identity-v1-depth64-r3-seed{}{}",
                search_seed(),
                if target_window {
                    "-target-window-v1"
                } else {
                    ""
                }
            ),
        ),
        Topology::OrientedSphere => (
            "GCS8",
            format!(
                "sphere-v1-oriented-identity-v1-depth64-r3-seed{}{}",
                search_seed(),
                if target_window {
                    "-target-window-v1"
                } else {
                    ""
                }
            ),
        ),
    };
    if h[0] != expected.0 || h[1] != expected.1 {
        let checkpoint_sphere = matches!(h[0], "GCS6" | "GCS8");
        let checkpoint_oriented = matches!(h[0], "GCS7" | "GCS8");
        if matches!(h[0], "GCS5" | "GCS6" | "GCS7" | "GCS8")
            && topology.is_sphere() != checkpoint_sphere
        {
            return Err("checkpoint topology mismatch".into());
        }
        if matches!(h[0], "GCS5" | "GCS6" | "GCS7" | "GCS8")
            && topology.is_oriented() != checkpoint_oriented
        {
            return Err("checkpoint symmetry mode mismatch".into());
        }
        return Err("checkpoint schema mismatch".into());
    }
    if h[2] != id {
        return Err("checkpoint job ID mismatch".into());
    }
    if strict_code(h[5], topology)? != *s || strict_code(h[6], topology)? != *t {
        return Err("checkpoint source/target mismatch".into());
    }
    let turn: usize = h[7].parse().map_err(|_| "invalid turn")?;
    if turn > 1 {
        return Err("invalid saved turn".into());
    }
    let cap = h[3].parse().map_err(|_| "bad saved cap")?;
    let budget = h[4].parse().map_err(|_| "bad saved state budget")?;
    let mut fronts: [Front; 2] = [
        Front::configured(s.clone(), topology, Some(t.clone()), target_window),
        Front::configured(t.clone(), topology, Some(s.clone()), target_window),
    ];
    for f in &mut fronts {
        f.nodes.clear();
        f.seen.clear();
        f.queue.clear();
        f.expanded.clear();
    }
    let mut scheduled = [HashSet::new(), HashSet::new()];
    let mut bursts = [false, false];
    for line in lines {
        let f: Vec<_> = line.split('\t').collect();
        match f.first().copied().unwrap_or("") {
            "N" => {
                if f.len() != 8 {
                    return Err("bad node checkpoint row".into());
                }
                let side = if f[1] == "L" {
                    0
                } else if f[1] == "R" {
                    1
                } else {
                    return Err("bad front id".into());
                };
                let id: usize = f[2].parse().map_err(|_| "bad node id")?;
                let parent: Option<usize> = if f[3] == "-" {
                    None
                } else {
                    Some(f[3].parse().map_err(|_| "bad parent id")?)
                };
                let depth = f[4].parse().map_err(|_| "bad depth")?;
                let movement = parse_move(f[5])?;
                let g = strict_code(f[6], topology)?;
                let cursor = f[7].parse().map_err(|_| "invalid cursor")?;
                if g.signs.len() > cap {
                    return Err("node above saved cap".into());
                }
                if id != fronts[side].nodes.len() {
                    return Err("noncontiguous node ids".into());
                }
                if let Some(par) = parent {
                    if par >= id || movement.is_none() || fronts[side].nodes[par].depth + 1 != depth
                    {
                        return Err("invalid predecessor".into());
                    }
                } else if id != 0
                    || depth != 0
                    || movement.is_some()
                    || g != if side == 0 { s.clone() } else { t.clone() }
                {
                    return Err("checkpoint root mismatch".into());
                }
                if fronts[side]
                    .seen
                    .insert(orbit_key(&g, topology), id)
                    .is_some()
                {
                    return Err("duplicate checkpoint state".into());
                }
                let priority = fronts[side]
                    .target
                    .as_ref()
                    .map(|target| target_score(&g, target, depth))
                    .unwrap_or(0);
                fronts[side].nodes.push(Node {
                    gc: g,
                    parent,
                    movement,
                    depth,
                    cursor,
                    priority,
                });
            }
            "Q" | "S" | "E" | "B" | "T" => {
                if f.len() != 3 {
                    return Err("bad scheduler row".into());
                }
                let side = match f[1] {
                    "L" => 0,
                    "R" => 1,
                    _ => return Err("bad front id".into()),
                };
                let x: usize = f[2].parse().map_err(|_| "bad scheduler integer")?;
                if f[0] == "T" {
                    fronts[side].selections = x;
                } else if f[0] == "B" {
                    if bursts[side] || x > 64 {
                        return Err("invalid burst".into());
                    }
                    bursts[side] = true;
                    fronts[side].burst = x;
                } else {
                    if x >= fronts[side].nodes.len() || !scheduled[side].insert(x) {
                        return Err("invalid/duplicate scheduler ID".into());
                    }
                    match f[0] {
                        "Q" => fronts[side].queue.push_back(x),
                        "S" => fronts[side].stack.push(x),
                        _ => {
                            fronts[side].expanded.insert(x);
                        }
                    }
                }
            }
            _ => return Err("unknown checkpoint row".into()),
        }
    }
    if bursts != [true, true]
        || fronts.iter().any(|f| {
            f.nodes.is_empty()
                || f.nodes[0].parent.is_some()
                || f.queue.iter().any(|&i| i >= f.nodes.len())
                || f.queue.len() + f.stack.len() + f.expanded.len() != f.nodes.len()
        })
    {
        return Err("invalid saved frontier".into());
    }
    let [left, right] = fronts;
    Ok((left, right, cap, budget, turn))
}
fn main() {
    if let Err(e) = main_run() {
        eprintln!("gauss_connect: {e}");
        std::process::exit(2)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const A: &str = "-1 -2 3 2 -4 5 1 -5 4 -3|-++--|2 3 10";
    const B: &str = "-1 -2 3 2 -4 5 1 -5 4 -3|-++--|0 6 7";

    fn certificate_roundtrips_one_move(
        dir: &std::path::Path,
        id: &str,
        source: &GaussCode,
        movement: Move,
        target: &GaussCode,
    ) {
        let topology = Topology::Sphere;
        let mut left = Front::new(source.clone(), topology);
        assert!(left.add(target.clone(), 0, movement).is_some());
        let right = Front::new(target.clone(), topology);
        let fronts = (left, right);
        let jobs = dir.join(format!("{id}.tsv"));
        let cert = dir.join(format!("{id}.cert"));
        fs::write(&jobs, format!("{id}\t{}\t{}\n", enc(source), enc(target))).unwrap();
        write_connection(id, source, target, &fronts, &cert).unwrap();
        let args = vec![
            jobs.to_string_lossy().to_string(),
            id.to_string(),
            cert.to_string_lossy().to_string(),
        ];
        verify_cli(&args, topology).unwrap();
    }

    #[test]
    fn all_eight_images_share_one_key_without_rewriting_nodes() {
        for gc in [code(A).unwrap(), code(B).unwrap(), code("||0").unwrap()] {
            let key = orbit_key(&gc, Topology::Plane);
            let mut front = Front::new(gc.clone(), Topology::Plane);
            for (_, img) in images(&gc) {
                assert_eq!(orbit_key(&img, Topology::Plane), key);
                // This attempted insertion must be discarded before its move
                // is used: symmetry-equivalent states need no fabricated path.
                assert!(front.add(img, 0, Move::R1Remove(1)).is_none());
            }
            assert_eq!(front.nodes.len(), 1);
            assert_eq!(front.nodes[0].gc, gc);
        }
        assert_ne!(
            orbit_key(&code(A).unwrap(), Topology::Plane),
            orbit_key(&code(B).unwrap(), Topology::Plane)
        );
    }

    #[test]
    fn meeting_names_the_exact_transform_between_raw_nodes() {
        let original = code(A).unwrap();
        for (_, left) in images(&original) {
            for (_, right) in images(&original) {
                let a = Front::new(left.clone(), Topology::Plane);
                let b = Front::new(right.clone(), Topology::Plane);
                for side in [0, 1] {
                    let (i, j, g) = meet_added(side, 0, &a, &b).unwrap();
                    assert_eq!((i, j), (0, 0));
                    assert_eq!(transform(g, &right, Topology::Plane).unwrap(), left);
                }
            }
        }
    }

    #[test]
    fn generated_moves_replay_with_exterior_regions_and_orbit_keys() {
        let cases = [
            A,
            B,
            "-1 1|-|0 1 2",
            "||0",
            "-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7",
        ];
        let mut kinds = HashSet::new();
        for raw in cases {
            let gc = code(raw).unwrap();
            let (moves, regs, out) = choices(&gc, 7, Topology::Plane);
            assert_eq!(moves, choices(&gc, 7, Topology::Plane).0);
            for mv in moves {
                kinds.insert(move_enc(&mv).split(':').next().unwrap().to_string());
                let child = apply_choice(&gc, &mv, &regs, &out, Topology::Plane);
                assert_eq!(code(&enc(&child)).unwrap(), child);
                assert!(replay(
                    &gc,
                    &child,
                    &[(gc.clone(), mv, child.clone())],
                    Topology::Plane
                ));
                let key = orbit_key(&child, Topology::Plane);
                for (_, img) in images(&child) {
                    assert_eq!(orbit_key(&img, Topology::Plane), key);
                }
            }
        }
        for kind in ["r1-", "r1+", "r2+", "r3"] {
            assert!(kinds.contains(kind));
        }
    }

    #[test]
    fn sphere_scheduling_preserves_moves_prioritizes_r3_and_uses_seed_ties() {
        let fixtures = [
            code_for("-1 2 1 -2|--|0", Topology::Sphere).unwrap(),
            code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", Topology::Sphere).unwrap(),
        ];
        let mut observed_r3_insertion = false;
        let mut observed_seed_order = false;
        for gc in &fixtures {
            let expected = sphere::enumerate_moves(gc, gc.crossings.len() / 2 + 2)
                .into_iter()
                .map(|movement| from_sphere_move(movement, gc))
                .map(|movement| move_enc(&movement))
                .collect::<HashSet<_>>();
            let order0 = sphere_choices_for_seed(gc, gc.crossings.len() / 2 + 2, 0);
            let actual = order0.iter().map(move_enc).collect::<HashSet<_>>();
            assert_eq!(actual, expected, "scheduling must retain every move");
            let order1 = sphere_choices_for_seed(gc, gc.crossings.len() / 2 + 2, 1);
            if order0.iter().map(move_enc).collect::<Vec<_>>()
                != order1.iter().map(move_enc).collect::<Vec<_>>()
            {
                observed_seed_order = true;
            }
            let useful = order0
                .iter()
                .enumerate()
                .filter(|(_, movement)| sphere_insertion_enables_r3(gc, movement))
                .map(|(i, _)| i)
                .collect::<Vec<_>>();
            if !useful.is_empty() {
                observed_r3_insertion = true;
                let last_useful = *useful.iter().max().unwrap();
                for (i, movement) in order0.iter().enumerate() {
                    if matches!(movement, Move::R1Add(..) | Move::R2Add(..))
                        && !sphere_insertion_enables_r3(gc, movement)
                    {
                        assert!(i > last_useful, "R3-enabling insertions should rank first");
                    }
                }
            }
        }
        assert!(
            observed_r3_insertion,
            "fixture set should include useful insertions"
        );
        assert!(
            observed_seed_order,
            "different seeds should change tie order"
        );
    }

    #[test]
    fn useful_insertions_precede_others_without_dropping_them() {
        let gc = code(A).unwrap();
        let (moves, regs, out) = choices(&gc, 8, Topology::Plane);
        let proved = Move::R1Add(8, 1, 0);
        assert!(insertion_enables_r3(&gc, &proved, &regs, &out));
        let useful = moves.iter().position(|m| m == &proved).unwrap();
        for (i, m) in moves.iter().enumerate() {
            if matches!(m, Move::R1Add(..) | Move::R2Add(..))
                && !insertion_enables_r3(&gc, m, &regs, &out)
            {
                assert!(i > useful);
            }
        }
        let empty = code("||0").unwrap();
        let (em, er, eo) = choices(&empty, 1, Topology::Plane);
        assert_eq!(em.len(), 4);
        assert!(em
            .iter()
            .all(|m| !insertion_enables_r3(&empty, m, &er, &eo)));
    }

    #[test]
    fn depth_burst_returns_to_deferred_alternatives() {
        let mut front = Front::new(code(A).unwrap(), Topology::Plane);
        front.queue = VecDeque::from([0]);
        front.stack = vec![1];
        front.burst = 63;
        assert_eq!(front.next_parent(), Some(1));
        front.stack.push(2);
        assert_eq!(front.next_parent(), Some(0));
        assert_eq!(front.queue, VecDeque::from([2]));
        assert_eq!(front.burst, 1);
    }

    #[test]
    fn spherical_exterior_monogon_is_a_legal_move_only_in_sphere_mode() {
        let raw = "-1 1|-|1";
        let planar = code(raw).unwrap();
        let planar_regions = regions(&build_pd(&planar));
        assert!(search_r1(&planar, &planar_regions).is_empty());
        assert!(!choices(&planar, 1, Topology::Plane)
            .0
            .iter()
            .any(|m| matches!(m, Move::R1Remove(_))));

        let sphere_gc = code_for(raw, Topology::Sphere).unwrap();
        let movement = sphere::enumerate_moves(&sphere_gc, 1)
            .into_iter()
            .find(|m| matches!(m, SphereMove::RemoveR1(_)))
            .unwrap();
        let local = from_sphere_move(movement.clone(), &sphere_gc);
        let target = sphere::apply_move(&sphere_gc, &movement);
        assert!(target.crossings.is_empty());
        assert!(replay(
            &sphere_gc,
            &target,
            &[(sphere_gc.clone(), local, target.clone())],
            Topology::Sphere
        ));
    }

    #[test]
    fn spherical_rii_and_r3_edges_replay_and_reject_illegal_descriptions() {
        let rii_source = code_for("-1 2 1 -2|--|0", Topology::Sphere).unwrap();
        let rii_add = sphere::enumerate_moves(&rii_source, 4)
            .into_iter()
            .find(|m| matches!(m, SphereMove::AddR2 { .. }))
            .unwrap();
        let rii_target = sphere::apply_move(&rii_source, &rii_add);
        let rii_local = from_sphere_move(rii_add.clone(), &rii_source);
        assert!(replay(
            &rii_source,
            &rii_target,
            &[(rii_source.clone(), rii_local.clone(), rii_target.clone())],
            Topology::Sphere
        ));
        let cert_dir = std::env::temp_dir().join(format!(
            "gauss-connect-move-certs-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&cert_dir).unwrap();
        certificate_roundtrips_one_move(
            &cert_dir,
            "rii",
            &rii_source,
            rii_local.clone(),
            &rii_target,
        );
        let remove = sphere::enumerate_moves(&rii_target, 4)
            .into_iter()
            .find(|m| {
                matches!(m, SphereMove::RemoveR2(_))
                    && sphere::apply_move(&rii_target, m) == rii_source
            })
            .unwrap();
        let remove_local = from_sphere_move(remove, &rii_target);
        let mut bad_labels = remove_local.clone();
        if let Move::R2Remove(_, labels) = &mut bad_labels {
            labels[0] = labels[0].saturating_add(1);
        }
        assert!(!replay(
            &rii_target,
            &rii_source,
            &[(rii_target.clone(), bad_labels, rii_source.clone())],
            Topology::Sphere
        ));
        assert!(replay(
            &rii_target,
            &rii_source,
            &[(rii_target.clone(), remove_local, rii_source.clone())],
            Topology::Sphere
        ));

        let r3_source = code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", Topology::Sphere).unwrap();
        let r3 = sphere::enumerate_moves(&r3_source, 5)
            .into_iter()
            .find(|m| matches!(m, SphereMove::R3 { .. }))
            .unwrap();
        let r3_target = sphere::apply_move(&r3_source, &r3);
        let r3_local = from_sphere_move(r3.clone(), &r3_source);
        assert!(replay(
            &r3_source,
            &r3_target,
            &[(r3_source.clone(), r3_local.clone(), r3_target.clone())],
            Topology::Sphere
        ));
        certificate_roundtrips_one_move(&cert_dir, "r3", &r3_source, r3_local.clone(), &r3_target);
        let mut bad_r3 = r3_local;
        if let Move::R3(_, triangle) = &mut bad_r3 {
            triangle[0].0 = triangle[0].0.saturating_add(1);
        }
        assert!(!replay(
            &r3_source,
            &r3_target,
            &[(r3_source.clone(), bad_r3, r3_target.clone())],
            Topology::Sphere
        ));
        fs::remove_dir_all(cert_dir).unwrap();
        assert!(!replay(
            &r3_source,
            &r3_target,
            &[(
                r3_source.clone(),
                Move::R1Remove(i32::MAX),
                r3_target.clone()
            )],
            Topology::Sphere
        ));
    }

    #[test]
    fn sphere_certificate_requires_canonical_codes_and_sphere_header() {
        assert!(strict_code("-2 1|-|1", Topology::Sphere).is_err());
        assert!(strict_code("1 2 -1", Topology::Sphere).is_err());
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-verify-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let jobs = dir.join("jobs.tsv");
        let cert = dir.join("sphere.cert");
        fs::write(&jobs, "empty\t||0\t||0\n").unwrap();
        fs::write(
            &cert,
            "connected-sphere-v1\tempty\tidentity\t||0\t||0\t0\tsphere-v1\ntransform\tidentity\t||0\n",
        )
        .unwrap();
        let args = vec![
            jobs.to_string_lossy().to_string(),
            "empty".into(),
            cert.to_string_lossy().to_string(),
        ];
        assert!(verify_cli(&args, Topology::Sphere).is_ok());
        assert!(verify_cli(&args, Topology::Plane).is_err());
        fs::write(
            &cert,
            "connected\tempty\tidentity\t||0\t||0\t0\ntransform\tidentity\t||0\n",
        )
        .unwrap();
        assert!(verify_cli(&args, Topology::Sphere).is_err());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn spherical_symmetry_terminal_is_named_and_verified() {
        let topology = Topology::Sphere;
        let source = code_for("-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7", topology).unwrap();
        let (_, target) = topology
            .images(&source)
            .into_iter()
            .find(|(name, image)| *name != "identity" && image != &source)
            .unwrap();
        let fronts = (
            Front::new(source.clone(), topology),
            Front::new(target.clone(), topology),
        );
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-symmetry-cert-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let jobs = dir.join("sym.tsv");
        let cert = dir.join("sym.cert");
        fs::write(&jobs, format!("sym\t{}\t{}\n", enc(&source), enc(&target))).unwrap();
        write_connection("sym", &source, &target, &fronts, &cert).unwrap();
        let header = fs::read_to_string(&cert).unwrap();
        assert!(header.starts_with("connected-sphere-v1\tsym\t"));
        assert!(!header.starts_with("connected-sphere-v1\tsym\tidentity\t"));
        let args = vec![
            jobs.to_string_lossy().to_string(),
            "sym".into(),
            cert.to_string_lossy().to_string(),
        ];
        verify_cli(&args, topology).unwrap();
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn checkpoint_headers_bind_search_topology() {
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-checkpoint-{}-{}",
            std::process::id(),
            search_seed()
        ));
        fs::create_dir_all(&dir).unwrap();
        let sphere_code = code_for("||0", Topology::Sphere).unwrap();
        let sphere_front = Front::new(sphere_code.clone(), Topology::Sphere);
        let sphere_path = dir.join("sphere.chk");
        save_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            2,
            2,
            &sphere_front,
            &sphere_front,
            0,
            Topology::Sphere,
        )
        .unwrap();
        assert!(load_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Sphere
        )
        .is_ok());
        assert!(load_state(
            &sphere_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Plane
        )
        .err()
        .unwrap()
        .contains("topology mismatch"));

        let plane_code = code("||0").unwrap();
        let plane_front = Front::new(plane_code.clone(), Topology::Plane);
        let plane_path = dir.join("plane.chk");
        save_state(
            &plane_path,
            "job",
            &plane_code,
            &plane_code,
            2,
            2,
            &plane_front,
            &plane_front,
            0,
            Topology::Plane,
        )
        .unwrap();
        assert!(fs::read_to_string(&plane_path)
            .unwrap()
            .starts_with("GCS5\tall8-depth64-r3-seed0\t"));
        assert!(load_state(
            &plane_path,
            "job",
            &sphere_code,
            &sphere_code,
            Topology::Sphere
        )
        .err()
        .unwrap()
        .contains("topology mismatch"));
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn oriented_mode_does_not_fold_a_one_crossing_symmetry() {
        let source = code("-1 1|-|0 1 2").unwrap();
        let (name, target) = images(&source)
            .into_iter()
            .find(|(name, image)| *name != "identity" && image != &source)
            .unwrap();
        let oriented_source = Front::new(source.clone(), Topology::OrientedPlane);
        let oriented_target = Front::new(target.clone(), Topology::OrientedPlane);
        assert_ne!(
            orbit_key(&source, Topology::OrientedPlane),
            orbit_key(&target, Topology::OrientedPlane)
        );
        assert!(intersect(&oriented_source, &oriented_target).is_none());

        let unoriented_source = Front::new(source, Topology::Plane);
        let unoriented_target = Front::new(target, Topology::Plane);
        assert_eq!(
            intersect(&unoriented_source, &unoriented_target).unwrap().2,
            name
        );
    }

    #[test]
    fn oriented_r1_certificates_replay_in_plane_and_sphere() {
        for (topology, raw, header) in [
            (
                Topology::OrientedPlane,
                "-1 1|-|0 1 2",
                "connected-planar-oriented-v1",
            ),
            (
                Topology::OrientedSphere,
                "-1 1|-|1",
                "connected-sphere-oriented-v1",
            ),
        ] {
            let source = code_for(raw, topology).unwrap();
            let empty = code_for("||0", topology).unwrap();
            let moves = choices(&source, 1, topology).0;
            let (movement, target) = moves
                .into_iter()
                .find_map(|m| {
                    let child = apply_choice(&source, &m, &vec![], &vec![], topology);
                    (child == empty).then_some((m, child))
                })
                .expect("one-crossing diagram should reduce by R1");
            assert!(replay(
                &source,
                &target,
                &[(source.clone(), movement.clone(), target.clone())],
                topology
            ));
            let mut left = Front::new(source.clone(), topology);
            left.add(target.clone(), 0, movement).unwrap();
            let right = Front::new(target.clone(), topology);
            let fronts = (left, right);
            let dir = std::env::temp_dir().join(format!(
                "gauss-connect-oriented-r1-{}-{}",
                std::process::id(),
                header
            ));
            fs::create_dir_all(&dir).unwrap();
            let jobs = dir.join("jobs.tsv");
            let cert = dir.join("connection.cert");
            fs::write(&jobs, format!("r1\t{}\t{}\n", enc(&source), enc(&target))).unwrap();
            write_connection("r1", &source, &target, &fronts, &cert).unwrap();
            assert!(fs::read_to_string(&cert).unwrap().starts_with(header));
            verify_cli(
                &vec![
                    jobs.to_string_lossy().to_string(),
                    "r1".into(),
                    cert.to_string_lossy().to_string(),
                ],
                topology,
            )
            .unwrap();
            fs::remove_dir_all(dir).unwrap();
        }
    }

    #[test]
    fn oriented_verifier_rejects_legacy_all8_certificate_and_checkpoint() {
        let dir = std::env::temp_dir().join(format!(
            "gauss-connect-oriented-mode-{}",
            std::process::id()
        ));
        fs::create_dir_all(&dir).unwrap();
        let empty = code_for("||0", Topology::Plane).unwrap();
        let jobs = dir.join("jobs.tsv");
        let cert = dir.join("legacy.cert");
        fs::write(&jobs, "empty\t||0\t||0\n").unwrap();
        fs::write(
            &cert,
            "connected\tempty\tidentity\t||0\t||0\t0\ntransform\tidentity\t||0\n",
        )
        .unwrap();
        let args = vec![
            jobs.to_string_lossy().to_string(),
            "empty".into(),
            cert.to_string_lossy().to_string(),
        ];
        assert!(verify_cli(&args, Topology::Plane).is_ok());
        assert!(verify_cli(&args, Topology::OrientedPlane).is_err());

        let all8 = Front::new(empty.clone(), Topology::Plane);
        let checkpoint = dir.join("all8.chk");
        save_state(
            &checkpoint,
            "empty",
            &empty,
            &empty,
            2,
            2,
            &all8,
            &all8,
            0,
            Topology::Plane,
        )
        .unwrap();
        assert!(load_state(
            &checkpoint,
            "empty",
            &empty,
            &empty,
            Topology::OrientedPlane
        )
        .err()
        .unwrap()
        .contains("symmetry mode mismatch"));
        fs::remove_dir_all(dir).unwrap();
    }
}
