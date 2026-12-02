//! Standalone, bounded Reidemeister-path tracer for extended Gauss-code rows.
//!
//! This binary is intentionally separate from the classifier and emits one
//! replayable JSON object per input row.

use knotoid::{
    add_r1, add_r2, apply_r3, build_pd, change_sign, compare_gc, find_r3, mir_sym, mirror, regions,
    remove_r1, remove_r2, reverse_direction, search_r1, search_r2, search_random, sign_outside,
    GaussCode, Region, Rng, SearchOutcome,
};
use std::collections::{HashMap, HashSet, VecDeque};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
enum Move {
    RemoveR1 {
        label: i32,
    },
    RemoveR2 {
        site: [i32; 4],
        labels: [i32; 4],
    },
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

#[derive(Clone)]
struct Edge {
    next: GaussCode,
    movement: Move,
}

#[derive(Clone)]
struct Parent {
    previous: GaussCode,
    movement: Move,
}

#[derive(Clone)]
struct Options {
    input: PathBuf,
    max_extra: usize,
    max_nodes: usize,
    max_depth: Option<usize>,
    involution: bool,
    crossing_decrease: bool,
    output: Option<PathBuf>,
    random_seed: Option<u64>,
    cap: Option<usize>,
    random_depth: Option<usize>,
    find_round_start: Option<u64>,
    find_round_end: Option<u64>,
    row_index: Option<u64>,
    row_indices: Option<PathBuf>,
    base_seed: u64,
    target_diagnostics: Option<PathBuf>,
}

fn parse_options() -> Result<Options, String> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.len() < 3 {
        return Err("usage: gauss_trace FILE MAX_EXTRA MAX_NODES [--max-depth N] [--crossing-decrease] [--involution] [--output FILE] [--random-seed S --cap C --depth D | --find-round-start R --find-round-end R --row-index I --base-seed B --cap C --depth D]".into());
    }
    let input = PathBuf::from(&args[0]);
    let max_extra = args[1].parse().map_err(|_| "invalid MAX_EXTRA")?;
    let max_nodes = args[2].parse().map_err(|_| "invalid MAX_NODES")?;
    let mut max_depth = None;
    let mut involution = false;
    let mut crossing_decrease = false;
    let mut output = None;
    let mut random_seed = None;
    let mut cap = None;
    let mut random_depth = None;
    let mut find_round_start = None;
    let mut find_round_end = None;
    let mut row_index = None;
    let mut row_indices = None;
    let mut base_seed = 242;
    let mut target_diagnostics = None;
    let mut i = 3;
    while i < args.len() {
        match args[i].as_str() {
            "--max-depth" => {
                i += 1;
                max_depth = Some(
                    args.get(i)
                        .ok_or("--max-depth needs a value")?
                        .parse()
                        .map_err(|_| "invalid --max-depth")?,
                );
            }
            "--involution" => involution = true,
            "--crossing-decrease" => crossing_decrease = true,
            "--output" => {
                i += 1;
                output = Some(PathBuf::from(args.get(i).ok_or("--output needs a path")?));
            }
            "--random-seed" => {
                i += 1;
                random_seed = Some(
                    args.get(i)
                        .ok_or("--random-seed needs a value")?
                        .parse()
                        .map_err(|_| "invalid --random-seed")?,
                );
            }
            "--cap" => {
                i += 1;
                cap = Some(
                    args.get(i)
                        .ok_or("--cap needs a value")?
                        .parse()
                        .map_err(|_| "invalid --cap")?,
                );
            }
            "--depth" => {
                i += 1;
                random_depth = Some(
                    args.get(i)
                        .ok_or("--depth needs a value")?
                        .parse()
                        .map_err(|_| "invalid --depth")?,
                );
            }
            "--find-round-start" => {
                i += 1;
                find_round_start = Some(
                    args.get(i)
                        .ok_or("--find-round-start needs a value")?
                        .parse()
                        .map_err(|_| "invalid --find-round-start")?,
                );
            }
            "--find-round-end" => {
                i += 1;
                find_round_end = Some(
                    args.get(i)
                        .ok_or("--find-round-end needs a value")?
                        .parse()
                        .map_err(|_| "invalid --find-round-end")?,
                );
            }
            "--row-index" => {
                i += 1;
                row_index = Some(
                    args.get(i)
                        .ok_or("--row-index needs a value")?
                        .parse()
                        .map_err(|_| "invalid --row-index")?,
                );
            }
            "--row-indices" => {
                i += 1;
                row_indices = Some(PathBuf::from(
                    args.get(i).ok_or("--row-indices needs a path")?,
                ));
            }
            "--base-seed" => {
                i += 1;
                base_seed = args
                    .get(i)
                    .ok_or("--base-seed needs a value")?
                    .parse()
                    .map_err(|_| "invalid --base-seed")?;
            }
            "--target-diagnostics" => {
                i += 1;
                target_diagnostics = Some(PathBuf::from(
                    args.get(i).ok_or("--target-diagnostics needs a path")?,
                ));
            }
            other => return Err(format!("unknown option: {other}")),
        }
        i += 1;
    }
    let scanning = find_round_start.is_some() || find_round_end.is_some();
    if random_seed.is_some() && scanning {
        return Err("--random-seed and round scanning are mutually exclusive".into());
    }
    if random_seed.is_some() && target_diagnostics.is_some() {
        return Err("--target-diagnostics is for round scans, not a single-seed trace".into());
    }
    if random_seed.is_some() || scanning {
        if cap.is_none() || random_depth.is_none() {
            return Err("random tracing requires --cap and --depth".into());
        }
        if scanning
            && (find_round_start.is_none()
                || find_round_end.is_none()
                || (row_index.is_none() && row_indices.is_none()))
        {
            return Err(
                "round scanning requires both round bounds and either --row-index or --row-indices"
                    .into(),
            );
        }
        if row_index.is_some() && row_indices.is_some() {
            return Err("use only one of --row-index and --row-indices".into());
        }
        if crossing_decrease {
            return Err(
                "random tracing follows classifier compare_gc targets; omit --crossing-decrease"
                    .into(),
            );
        }
        if find_round_end < find_round_start {
            return Err("round end precedes round start".into());
        }
    } else if target_diagnostics.is_some() {
        return Err("--target-diagnostics requires random tracing".into());
    } else if row_indices.is_some() {
        return Err("--row-indices requires random tracing".into());
    }
    Ok(Options {
        input,
        max_extra,
        max_nodes,
        max_depth,
        involution,
        crossing_decrease,
        output,
        random_seed,
        cap,
        random_depth,
        find_round_start,
        find_round_end,
        row_index,
        row_indices,
        base_seed,
        target_diagnostics,
    })
}

fn parse_gc(line: &str, line_no: usize) -> Result<GaussCode, String> {
    let fields: Vec<_> = line.split('\t').collect();
    if fields.len() < 3 {
        return Err(format!(
            "line {line_no}: expected at least three tab-separated Gauss-code fields"
        ));
    }
    let crossings: Vec<i32> = fields[0]
        .split_whitespace()
        .map(|x| {
            x.parse()
                .map_err(|_| format!("line {line_no}: invalid crossing visit `{x}`"))
        })
        .collect::<Result<_, _>>()?;
    let signs: Vec<i32> = fields[1]
        .chars()
        .map(|c| match c {
            '+' => Ok(1),
            '-' => Ok(-1),
            _ => Err(format!("line {line_no}: invalid crossing sign `{c}`")),
        })
        .collect::<Result<_, _>>()?;
    let endpoints: Vec<i32> = fields[2]
        .split_whitespace()
        .map(|x| {
            x.parse()
                .map_err(|_| format!("line {line_no}: invalid exterior arc `{x}`"))
        })
        .collect::<Result<_, _>>()?;
    let n = signs.len();
    if crossings.len() != 2 * n {
        return Err(format!(
            "line {line_no}: crossing visits and signs disagree"
        ));
    }
    let mut seen = vec![[false; 2]; n + 1];
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if label == 0 || label > n || seen[label][usize::from(x > 0)] {
            return Err(format!(
                "line {line_no}: each crossing must occur once over and once under"
            ));
        }
        seen[label][usize::from(x > 0)] = true;
    }
    if seen.iter().skip(1).any(|v| !v[0] || !v[1]) {
        return Err(format!(
            "line {line_no}: crossing labels must be contiguous and complete"
        ));
    }
    if endpoints.is_empty() || endpoints.iter().any(|&x| x < 0 || x as usize > 2 * n) {
        return Err(format!("line {line_no}: invalid exterior arc set"));
    }
    if endpoints.iter().copied().collect::<HashSet<_>>().len() != endpoints.len() {
        return Err(format!(
            "line {line_no}: exterior arc set contains duplicates"
        ));
    }
    if n == 0 && endpoints != [0] {
        return Err(format!(
            "line {line_no}: empty diagram must use exterior arc [0]"
        ));
    }
    let mut next_label = 1usize;
    let mut opened = HashSet::new();
    for &x in &crossings {
        let label = x.unsigned_abs() as usize;
        if !opened.contains(&label) {
            if label != next_label {
                return Err(format!(
                    "line {line_no}: crossing labels must follow first-appearance order"
                ));
            }
            opened.insert(label);
            next_label += 1;
        }
    }
    let gc = GaussCode {
        crossings,
        signs,
        endpoints,
    };
    let regs = regions(&build_pd(&gc));
    let exterior_matches = regs
        .iter()
        .filter(|r| {
            r.iter().map(|x| x.0).collect::<HashSet<_>>() == gc.endpoints.iter().copied().collect()
        })
        .count();
    if n > 0
        && (regs.len() != n + 1 || exterior_matches != 1 || sign_outside(&gc, &regs).is_empty())
    {
        return Err(format!("line {line_no}: exterior is not a traced face"));
    }
    Ok(gc)
}

fn parse_saved_target(value: &str, row_no: usize) -> Result<Option<GaussCode>, String> {
    if value.is_empty() {
        return Ok(None);
    }
    let decoded = value.replace("\\t", "\t");
    parse_gc(&decoded, row_no).map(Some)
}

fn triangles_are_safe(gc: &GaussCode, triangle: &Region) -> bool {
    if triangle.len() != 3 {
        return false;
    }
    if triangle
        .iter()
        .any(|(arc, _)| *arc <= 0 || *arc >= gc.crossings.len() as i32)
    {
        return false;
    }
    let arc_set: HashSet<i32> = triangle.iter().map(|(arc, _)| *arc).collect();
    if arc_set.len() != 3 || arc_set == gc.endpoints.iter().copied().collect() {
        return false;
    }
    let visit_positions: HashSet<i32> = triangle
        .iter()
        .flat_map(|(arc, _)| [arc - 1, *arc])
        .collect();
    if visit_positions.len() != 6 {
        return false;
    }
    let labels: HashSet<i32> = triangle
        .iter()
        .map(|(arc, _)| gc.crossings[*arc as usize - 1].abs())
        .collect();
    if labels.len() != 3 {
        return false;
    }
    let mut has_pp = false;
    let mut has_mm = false;
    let mut has_mixed = false;
    for &(arc, _) in triangle {
        let a = gc.crossings[arc as usize - 1].signum();
        let b = gc.crossings[arc as usize].signum();
        if a == 1 && b == 1 {
            has_pp = true;
        } else if a == -1 && b == -1 {
            has_mm = true;
        } else {
            has_mixed = true;
        }
    }
    // Keep only the per-face pattern with one ++, one --, and one mixed pair.
    has_pp && has_mm && has_mixed
}

fn moves_from(gc: &GaussCode, cap: usize) -> Vec<Edge> {
    let regs = regions(&build_pd(gc));
    let out = sign_outside(gc, &regs);
    let r1 = search_r1(gc, &regs);
    let r2 = search_r2(gc, &r1, &regs);
    let mut edges = Vec::new();
    for label in r1 {
        edges.push(Edge {
            next: remove_r1(gc, label),
            movement: Move::RemoveR1 { label },
        });
    }
    for site in r2 {
        let labels = site.map(|i| gc.crossings[i as usize]);
        edges.push(Edge {
            next: remove_r2(gc, &site, &regs, &out),
            movement: Move::RemoveR2 { site, labels },
        });
    }
    let (r3, triangles) = find_r3(gc, &regs);
    for (where_, triangle) in r3.into_iter().zip(triangles) {
        if triangles_are_safe(gc, &triangle) {
            edges.push(Edge {
                next: apply_r3(gc, &where_, &triangle, &regs),
                movement: Move::R3 { where_, triangle },
            });
        }
    }
    let n = gc.crossings.len() / 2;
    if n < cap {
        for arc in 0..gc.crossings.len() as i32 + 1 {
            for sign in [-1, 1] {
                for over in [0, 1] {
                    edges.push(Edge {
                        next: add_r1(gc, &regs, (arc, 1), sign, over),
                        movement: Move::AddR1 { arc, sign, over },
                    });
                }
            }
        }
    }
    if n.saturating_add(2) <= cap {
        for region in &regs {
            for i in 0..region.len() {
                for j in i + 1..region.len() {
                    let a = region[i];
                    let b = region[j];
                    if a.0 != b.0 || a.1 != b.1 {
                        for over in [0, 1] {
                            for side in [0, 1] {
                                edges.push(Edge {
                                    next: add_r2(gc, &out, a.0, a.1, b.0, b.1, over, side),
                                    movement: Move::AddR2 {
                                        a,
                                        b,
                                        over,
                                        region: side,
                                    },
                                });
                            }
                        }
                    }
                }
            }
        }
    }
    edges
}

fn transforms(gc: &GaussCode, involution: bool) -> Vec<(&'static str, GaussCode)> {
    let mut out = vec![("identity", gc.clone())];
    if involution {
        let mir = mirror(gc);
        let rev = reverse_direction(gc);
        let rev_mir = reverse_direction(&mir);
        let sym = change_sign(gc);
        let ms = mir_sym(gc);
        out.extend([
            ("mirror", mir),
            ("reverse", rev),
            ("reverse_mirror", rev_mir),
            ("change_sign", sym.clone()),
            ("reverse_change_sign", reverse_direction(&sym)),
            ("mir_sym", ms.clone()),
            ("reverse_mir_sym", reverse_direction(&ms)),
        ]);
    }
    out
}

fn smaller_transform(
    candidate: &GaussCode,
    original: &GaussCode,
    involution: bool,
    crossing_decrease: bool,
) -> Option<(&'static str, GaussCode)> {
    transforms(candidate, involution)
        .into_iter()
        .find(|(_, g)| {
            if crossing_decrease {
                g.signs.len() < original.signs.len()
            } else {
                compare_gc(g, original) == 1
            }
        })
}

fn trace(
    gc: &GaussCode,
    extra: usize,
    max_nodes: usize,
    max_depth: Option<usize>,
    involution: bool,
    crossing_decrease: bool,
) -> (
    String,
    GaussCode,
    Option<(&'static str, GaussCode)>,
    usize,
    Vec<(GaussCode, Move, GaussCode)>,
) {
    let cap = gc.signs.len().saturating_add(extra);
    if let Some(t) = smaller_transform(gc, gc, involution, crossing_decrease) {
        return ("reduction_found".into(), gc.clone(), Some(t), 0, vec![]);
    }
    let mut seen = HashSet::from([gc.clone()]);
    let mut depth = HashMap::from([(gc.clone(), 0usize)]);
    let mut parent: HashMap<GaussCode, Parent> = HashMap::new();
    let mut queue = VecDeque::from([gc.clone()]);
    let mut nodes = 0;
    let mut depth_cut = false;
    while let Some(state) = queue.pop_front() {
        if nodes >= max_nodes {
            return ("budget_exhausted".into(), state, None, nodes, vec![]);
        }
        nodes += 1;
        let d = depth[&state];
        if max_depth.map(|m| d >= m).unwrap_or(false) {
            depth_cut |= moves_from(&state, cap)
                .into_iter()
                .any(|edge| edge.next.signs.len() <= cap && !seen.contains(&edge.next));
            continue;
        }
        for edge in moves_from(&state, cap) {
            if edge.next.signs.len() > cap {
                continue;
            }
            if let Some(target) = smaller_transform(&edge.next, gc, involution, crossing_decrease) {
                parent.insert(
                    edge.next.clone(),
                    Parent {
                        previous: state.clone(),
                        movement: edge.movement.clone(),
                    },
                );
                let path = build_path(gc, &edge.next, &parent, Some((state, edge.movement)));
                if !replay(gc, &path) {
                    return (
                        "replay_failed".into(),
                        edge.next,
                        Some(target),
                        nodes,
                        vec![],
                    );
                }
                return (
                    "reduction_found".into(),
                    edge.next,
                    Some(target),
                    nodes,
                    path,
                );
            }
            if seen.insert(edge.next.clone()) {
                depth.insert(edge.next.clone(), d + 1);
                parent.insert(
                    edge.next.clone(),
                    Parent {
                        previous: state.clone(),
                        movement: edge.movement,
                    },
                );
                queue.push_back(edge.next);
            }
        }
    }
    let result = if depth_cut {
        "depth_exhausted"
    } else {
        "bounded_search_exhausted"
    };
    (result.into(), gc.clone(), None, nodes, vec![])
}

fn random_combos(regs: &[Region]) -> Vec<((i32, i32), (i32, i32))> {
    let mut combos = Vec::new();
    for region in regs {
        for i in 0..region.len() {
            for j in i + 1..region.len() {
                if region[i].0 != region[j].0 || region[i].1 != region[j].1 {
                    combos.push((region[i], region[j]));
                }
            }
        }
    }
    combos
}

fn random_reducing_transform(
    candidate: &GaussCode,
    original: &GaussCode,
    involution: bool,
) -> Option<(&'static str, GaussCode)> {
    let mir = mirror(candidate);
    let rev = reverse_direction(candidate);
    let rev_mir = reverse_direction(&mir);
    let mut images = vec![
        ("identity", candidate.clone()),
        ("mirror", mir),
        ("reverse", rev),
        ("reverse_mirror", rev_mir),
    ];
    if involution {
        let sym = change_sign(candidate);
        let ms = mir_sym(candidate);
        images.extend([
            ("change_sign", sym.clone()),
            ("reverse_change_sign", reverse_direction(&sym)),
            ("mir_sym", ms.clone()),
            ("reverse_mir_sym", reverse_direction(&ms)),
        ]);
    }
    images
        .into_iter()
        .find(|(_, gc)| compare_gc(gc, original) == 1)
}

/// Instrumented port of `search_random`. Keep RNG calls and move-list order
/// identical to the core routine; this records choices without drawing again.
fn random_trace(
    gc: &GaussCode,
    cap: usize,
    depth: usize,
    rng: &mut Rng,
    involution: bool,
) -> (
    String,
    GaussCode,
    Option<(&'static str, GaussCode)>,
    usize,
    Vec<(GaussCode, Move, GaussCode)>,
) {
    if let Some(t) = random_reducing_transform(gc, gc, involution) {
        return ("reduction_found".into(), gc.clone(), Some(t), 0, vec![]);
    }
    let cap = cap.max(gc.crossings.len() / 2);
    let mut current = gc.clone();
    let mut steps = Vec::new();
    let mut nodes = 0;
    for _ in 0..depth {
        let regs = regions(&build_pd(&current));
        let out = sign_outside(&current, &regs);
        let v1 = search_r1(&current, &regs);
        let v2 = search_r2(&current, &v1, &regs);
        let (v3, r3) = find_r3(&current, &regs);
        let n = current.crossings.len() / 2;
        let combos = if n + 2 <= cap {
            random_combos(&regs)
        } else {
            Vec::new()
        };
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
        let before = current.clone();
        let movement;
        current = match choice {
            0 => {
                let arc = rng.choice(current.crossings.len() + 1) as i32;
                let sign = [-1, 1][rng.choice(2)];
                let over = [0, 1][rng.choice(2)];
                movement = Move::AddR1 { arc, sign, over };
                add_r1(&current, &regs, (arc, 1), sign, over)
            }
            1 => {
                let label = v1[rng.choice(v1.len())];
                movement = Move::RemoveR1 { label };
                remove_r1(&current, label)
            }
            2 => {
                let site = v2[rng.choice(v2.len())];
                let labels = site.map(|i| current.crossings[i as usize]);
                movement = Move::RemoveR2 { site, labels };
                remove_r2(&current, &site, &regs, &out)
            }
            3 => {
                let (a, b) = combos[rng.choice(combos.len())];
                let over = [0, 1][rng.choice(2)];
                let region = [0, 1][rng.choice(2)];
                movement = Move::AddR2 { a, b, over, region };
                add_r2(&current, &out, a.0, a.1, b.0, b.1, over, region)
            }
            _ => {
                let i = rng.choice(v3.len());
                let where_ = v3[i].clone();
                let triangle = r3[i].clone();
                movement = Move::R3 {
                    where_: where_.clone(),
                    triangle: triangle.clone(),
                };
                apply_r3(&current, &where_, &triangle, &regs)
            }
        };
        nodes += 1;
        if current != before {
            steps.push((before, movement, current.clone()));
        }
        if let Some(t) = random_reducing_transform(&current, gc, involution) {
            return ("reduction_found".into(), current, Some(t), nodes, steps);
        }
    }
    loop {
        let regs = regions(&build_pd(&current));
        let out = sign_outside(&current, &regs);
        let v1 = search_r1(&current, &regs);
        let v2 = search_r2(&current, &v1, &regs);
        if v1.is_empty() && v2.is_empty() {
            break;
        }
        let before = current.clone();
        let movement;
        current = if !v1.is_empty() && (v2.is_empty() || rng.choice(2) == 0) {
            let label = v1[rng.choice(v1.len())];
            movement = Move::RemoveR1 { label };
            remove_r1(&current, label)
        } else {
            let site = v2[rng.choice(v2.len())];
            let labels = site.map(|i| current.crossings[i as usize]);
            movement = Move::RemoveR2 { site, labels };
            remove_r2(&current, &site, &regs, &out)
        };
        nodes += 1;
        if current != before {
            steps.push((before, movement, current.clone()));
        }
        if let Some(t) = random_reducing_transform(&current, gc, involution) {
            return ("reduction_found".into(), current, Some(t), nodes, steps);
        }
    }
    (
        "random_budget_exhausted".into(),
        current,
        None,
        nodes,
        steps,
    )
}

fn json_random_result(
    gc: &GaussCode,
    result: &str,
    terminal: &GaussCode,
    target: Option<(&str, &GaussCode)>,
    nodes: usize,
    opts: &Options,
    steps: &[(GaussCode, Move, GaussCode)],
    seed: u64,
    round: Option<u64>,
    row_index: u64,
) -> String {
    let old_crossing_cap = gc.signs.len() + opts.max_extra;
    let mut trace_opts = opts.clone();
    // The verifier uses this flag to permit the recorded quotient transform.
    // Classifier random search always checks at least mir/rev/rev-mir.
    trace_opts.involution = true;
    // Random mode has no node budget. The existing trace schema requires a
    // max_nodes field, so set it to at least the observed operation count.
    trace_opts.max_nodes = trace_opts.max_nodes.max(nodes);
    let effective_cap = opts.cap.unwrap_or(gc.signs.len()).max(gc.signs.len());
    let total_move_bound = opts.random_depth.unwrap_or(0).saturating_add(effective_cap);
    let base = json_result(gc, result, terminal, target, nodes, &trace_opts, steps)
        .replace(
            &format!("\"max_crossings\":{old_crossing_cap}"),
            &format!("\"max_crossings\":{}", effective_cap),
        )
        .replace(
            "\"max_depth\":null",
            &format!("\"max_depth\":{total_move_bound}"),
        );
    let mut value = base.trim_end_matches('}').to_owned();
    value.push_str(&format!(",\"random_seed\":{seed},\"round\":{},\"row_index\":{row_index},\"cap\":{},\"random_depth\":{},\"max_tail_moves\":{},\"classifier_involution_option\":{}", round.map(|x| x.to_string()).unwrap_or_else(|| "null".into()), opts.cap.unwrap_or(0), opts.random_depth.unwrap_or(0), effective_cap, opts.involution));
    value.push('}');
    value
}

fn build_path(
    start: &GaussCode,
    last: &GaussCode,
    parent: &HashMap<GaussCode, Parent>,
    final_edge: Option<(GaussCode, Move)>,
) -> Vec<(GaussCode, Move, GaussCode)> {
    let mut rev = Vec::new();
    let mut child = last.clone();
    if let Some((previous, movement)) = final_edge {
        rev.push((previous, movement, child.clone()));
        child = rev.last().unwrap().0.clone();
    }
    while &child != start {
        let p = match parent.get(&child) {
            Some(p) => p,
            None => return vec![],
        };
        rev.push((p.previous.clone(), p.movement.clone(), child.clone()));
        child = p.previous.clone();
    }
    rev.reverse();
    rev
}

fn apply_move(gc: &GaussCode, movement: &Move) -> Option<GaussCode> {
    let regs = regions(&build_pd(gc));
    let out = sign_outside(gc, &regs);
    match movement {
        Move::RemoveR1 { label } => {
            if !search_r1(gc, &regs).contains(label) {
                return None;
            }
            Some(remove_r1(gc, *label))
        }
        Move::RemoveR2 { site, labels } => {
            if !search_r2(gc, &search_r1(gc, &regs), &regs).contains(site)
                || site.map(|i| gc.crossings[i as usize]) != *labels
            {
                return None;
            }
            Some(remove_r2(gc, site, &regs, &out))
        }
        Move::R3 { where_, triangle } => {
            let (found, triangles) = find_r3(gc, &regs);
            if !triangles_are_safe(gc, triangle)
                || !found
                    .iter()
                    .zip(triangles)
                    .any(|(w, t)| w == where_ && &t == triangle)
            {
                return None;
            }
            Some(apply_r3(gc, where_, triangle, &regs))
        }
        Move::AddR1 { arc, sign, over } => {
            if *arc < 0
                || *arc > gc.crossings.len() as i32
                || ![-1, 1].contains(sign)
                || ![0, 1].contains(over)
            {
                return None;
            }
            Some(add_r1(gc, &regs, (*arc, 1), *sign, *over))
        }
        Move::AddR2 { a, b, over, region } => {
            if ![0, 1].contains(over) || ![0, 1].contains(region) || *a == *b {
                return None;
            }
            let pair_exists = regs.iter().any(|r| {
                (0..r.len()).any(|i| {
                    (i + 1..r.len())
                        .any(|j| (r[i] == *a && r[j] == *b) || (r[i] == *b && r[j] == *a))
                })
            });
            if !pair_exists {
                return None;
            }
            Some(add_r2(gc, &out, a.0, a.1, b.0, b.1, *over, *region))
        }
    }
}

fn replay(start: &GaussCode, path: &[(GaussCode, Move, GaussCode)]) -> bool {
    let mut current = start.clone();
    for (before, movement, after) in path {
        if &current != before {
            return false;
        }
        match apply_move(&current, movement) {
            Some(next) if &next == after => current = next,
            _ => return false,
        }
    }
    true
}

fn jgc(gc: &GaussCode) -> String {
    let arr = |v: &[i32]| {
        format!(
            "[{}]",
            v.iter()
                .map(ToString::to_string)
                .collect::<Vec<_>>()
                .join(",")
        )
    };
    format!(
        "[{},{},{}]",
        arr(&gc.crossings),
        arr(&gc.signs),
        arr(&gc.endpoints)
    )
}

fn move_json(m: &Move) -> String {
    match m {
        Move::RemoveR1 { label } => format!("\"kind\":\"remove_r1\",\"args\":{{\"label\":{label}}}"),
        Move::RemoveR2 { site, labels } => format!("\"kind\":\"remove_r2\",\"args\":{{\"site\":[{},{},{},{}],\"labels\":[{},{},{},{}]}}",site[0],site[1],site[2],site[3],labels[0],labels[1],labels[2],labels[3]),
        Move::R3 { where_, triangle } => {
            let w = where_.iter().map(|p| format!("[{},{}]",p[0],p[1])).collect::<Vec<_>>().join(",");
            let t = triangle.iter().map(|p| format!("[{},{}]",p.0,p.1)).collect::<Vec<_>>().join(",");
            format!("\"kind\":\"r3\",\"args\":{{\"where\":[{w}],\"triangle\":[{t}]}}")
        }
        Move::AddR1 { arc, sign, over } => format!("\"kind\":\"add_r1\",\"args\":{{\"arc\":{arc},\"sign\":{sign},\"over\":{over}}}"),
        Move::AddR2 { a, b, over, region } => format!("\"kind\":\"add_r2\",\"args\":{{\"a\":[{},{}],\"b\":[{},{}],\"over\":{over},\"region\":{region}}}",a.0,a.1,b.0,b.1),
    }
}

fn json_result(
    gc: &GaussCode,
    result: &str,
    terminal: &GaussCode,
    target: Option<(&str, &GaussCode)>,
    nodes: usize,
    opts: &Options,
    steps: &[(GaussCode, Move, GaussCode)],
) -> String {
    let target_json = target
        .map(|(name, g)| format!("{{\"transform\":\"{name}\",\"gcode\":{}}}", jgc(g)))
        .unwrap_or_else(|| "null".into());
    let step_json = steps
        .iter()
        .map(|(before, m, after)| {
            format!(
                "{{\"before\":{},\"after\":{}, {}}}",
                jgc(before),
                jgc(after),
                move_json(m)
            )
        })
        .collect::<Vec<_>>()
        .join(",");
    format!("{{\"schema\":\"gauss-move-trace-v1\",\"input\":{},\"result\":\"{result}\",\"terminal\":{},\"target\":{target_json},\"nodes\":{nodes},\"max_crossings\":{},\"max_nodes\":{},\"max_depth\":{},\"involution\":{},\"crossing_decrease\":{},\"steps\":[{step_json}]}}", jgc(gc),jgc(terminal),gc.signs.len()+opts.max_extra,opts.max_nodes,opts.max_depth.map(|n|n.to_string()).unwrap_or_else(||"null".into()),opts.involution,opts.crossing_decrease)
}

fn output_aliases_input(input: &std::path::Path, output: &std::path::Path) -> bool {
    if let (Ok(a), Ok(b)) = (input.canonicalize(), output.canonicalize()) {
        if a == b {
            return true;
        }
    }
    if let (Ok(a), Ok(b)) = (std::fs::metadata(input), std::fs::metadata(output)) {
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            if a.dev() == b.dev() && a.ino() == b.ino() {
                return true;
            }
        }
        #[cfg(not(unix))]
        {
            let _ = (a, b);
        }
    }
    // Also catch equivalent paths when the output file does not exist yet.
    let input_abs = input.canonicalize().ok();
    let output_name = output.file_name();
    if let (Some(input_abs), Some(output_name)) = (input_abs, output_name) {
        if let (Some(input_parent), Ok(output_parent)) = (
            input_abs.parent(),
            output
                .parent()
                .unwrap_or_else(|| std::path::Path::new("."))
                .canonicalize(),
        ) {
            return input_parent == output_parent && input_abs.file_name() == Some(output_name);
        }
    }
    false
}

fn run() -> Result<(), String> {
    let opts = parse_options()?;
    let file = std::fs::File::open(&opts.input)
        .map_err(|e| format!("cannot open {}: {e}", opts.input.display()))?;
    let reader = BufReader::new(file);
    let stdout = std::io::stdout();
    if let Some(path) = &opts.output {
        if output_aliases_input(&opts.input, path) {
            return Err("output path aliases the input; choose a separate output file".into());
        }
    }
    let mut out: Box<dyn Write> = if let Some(path) = &opts.output {
        Box::new(
            std::fs::File::create(path)
                .map_err(|e| format!("cannot create {}: {e}", path.display()))?,
        )
    } else {
        Box::new(stdout.lock())
    };
    let target_rows = if let Some(path) = &opts.target_diagnostics {
        let contents = std::fs::read_to_string(path)
            .map_err(|e| format!("cannot read {}: {e}", path.display()))?;
        let mut rows = Vec::new();
        for (line_no, line) in contents.lines().enumerate() {
            if line_no == 0 && line.starts_with("row\t") {
                continue;
            }
            let fields: Vec<_> = line.split('\t').collect();
            let target = fields.get(3).copied();
            if let Some(target) = target {
                rows.push(parse_saved_target(target, line_no + 1)?);
            } else {
                return Err(format!(
                    "{} line {} lacks reduction_target field",
                    path.display(),
                    line_no + 1
                ));
            }
        }
        Some(rows)
    } else {
        None
    };
    let row_indices = if let Some(path) = &opts.row_indices {
        let contents = std::fs::read_to_string(path)
            .map_err(|e| format!("cannot read {}: {e}", path.display()))?;
        Some(
            contents
                .lines()
                .filter(|line| !line.trim().is_empty())
                .enumerate()
                .map(|(i, line)| {
                    line.trim().parse::<u64>().map_err(|_| {
                        format!(
                            "{} line {} is not a zero-based row index",
                            path.display(),
                            i + 1
                        )
                    })
                })
                .collect::<Result<Vec<_>, _>>()?,
        )
    } else {
        None
    };
    let mut data_i = 0usize;
    for (i, line) in reader.lines().enumerate() {
        let line = line.map_err(|e| format!("read line {}: {e}", i + 1))?;
        if line.trim().is_empty() {
            continue;
        }
        let gc = parse_gc(&line, i + 1)?;
        let source_row_index = if let Some(indices) = &row_indices {
            *indices.get(data_i).ok_or_else(|| {
                format!(
                    "{} has fewer entries than input rows",
                    opts.row_indices.as_ref().unwrap().display()
                )
            })?
        } else {
            opts.row_index.unwrap_or(0).wrapping_add(data_i as u64)
        };
        if let Some(seed) = opts.random_seed {
            let row_index = source_row_index;
            let saved_target = target_rows
                .as_ref()
                .and_then(|rows| rows.get(i))
                .cloned()
                .flatten();
            let mut rng = Rng::new(seed);
            let core = search_random(
                &gc,
                opts.cap.unwrap(),
                opts.random_depth.unwrap(),
                &mut Rng::new(seed),
                opts.involution,
                None,
            );
            let (result, terminal, target, nodes, steps) = random_trace(
                &gc,
                opts.cap.unwrap(),
                opts.random_depth.unwrap(),
                &mut rng,
                opts.involution,
            );
            let same = match (&core.outcome, target.as_ref()) {
                (SearchOutcome::Reduced { target: a }, Some((_, b))) => {
                    a == b && saved_target.as_ref().map(|t| t == a).unwrap_or(true)
                }
                (SearchOutcome::RandomBudgetExhausted, None) => true,
                _ => false,
            };
            if !same || core.nodes != nodes {
                return Err(format!("line {}: instrumented random trace diverged from search_random (nodes {} vs {})", i + 1, nodes, core.nodes));
            }
            let target_ref = target.as_ref().map(|(name, g)| (*name, g));
            writeln!(
                out,
                "{}",
                json_random_result(
                    &gc, &result, &terminal, target_ref, nodes, &opts, &steps, seed, None,
                    row_index
                )
            )
            .map_err(|e| e.to_string())?;
        } else if let Some(start_round) = opts.find_round_start {
            let row_index = source_row_index;
            let saved_target = target_rows
                .as_ref()
                .and_then(|rows| rows.get(i))
                .cloned()
                .flatten();
            let mut found = None;
            let end_round = opts.find_round_end.unwrap();
            for round in start_round..=end_round {
                let seed = opts
                    .base_seed
                    .wrapping_add(round.wrapping_mul(0x9E3779B97F4A7C15))
                    .wrapping_add(row_index);
                let mut test_rng = Rng::new(seed);
                let outcome = search_random(
                    &gc,
                    opts.cap.unwrap(),
                    opts.random_depth.unwrap(),
                    &mut test_rng,
                    opts.involution,
                    None,
                );
                if let SearchOutcome::Reduced {
                    target: core_target,
                } = outcome.outcome
                {
                    if saved_target
                        .as_ref()
                        .map(|t| t == &core_target)
                        .unwrap_or(true)
                    {
                        found = Some((round, seed));
                        break;
                    }
                }
            }
            if let Some((round, seed)) = found {
                let mut rng = Rng::new(seed);
                let core = search_random(
                    &gc,
                    opts.cap.unwrap(),
                    opts.random_depth.unwrap(),
                    &mut Rng::new(seed),
                    opts.involution,
                    None,
                );
                let (result, terminal, target, nodes, steps) = random_trace(
                    &gc,
                    opts.cap.unwrap(),
                    opts.random_depth.unwrap(),
                    &mut rng,
                    opts.involution,
                );
                let same = match (&core.outcome, target.as_ref()) {
                    (SearchOutcome::Reduced { target: a }, Some((_, b))) => {
                        a == b && saved_target.as_ref().map(|t| t == a).unwrap_or(true)
                    }
                    _ => false,
                };
                if !same || core.nodes != nodes {
                    return Err(format!("line {} round {round}: instrumented random trace diverged from search_random", i + 1));
                }
                let target_ref = target.as_ref().map(|(name, g)| (*name, g));
                writeln!(
                    out,
                    "{}",
                    json_random_result(
                        &gc,
                        &result,
                        &terminal,
                        target_ref,
                        nodes,
                        &opts,
                        &steps,
                        seed,
                        Some(round),
                        row_index
                    )
                )
                .map_err(|e| e.to_string())?;
            } else {
                let seed = opts
                    .base_seed
                    .wrapping_add(end_round.wrapping_mul(0x9E3779B97F4A7C15))
                    .wrapping_add(row_index);
                let mut rng = Rng::new(seed);
                let last = search_random(
                    &gc,
                    opts.cap.unwrap(),
                    opts.random_depth.unwrap(),
                    &mut rng,
                    opts.involution,
                    None,
                );
                writeln!(
                    out,
                    "{}",
                    json_random_result(
                        &gc,
                        "random_budget_exhausted",
                        &gc,
                        None,
                        last.nodes,
                        &opts,
                        &[],
                        seed,
                        Some(end_round),
                        row_index
                    )
                )
                .map_err(|e| e.to_string())?;
            }
        } else {
            let (result, terminal, target, nodes, steps) = trace(
                &gc,
                opts.max_extra,
                opts.max_nodes,
                opts.max_depth,
                opts.involution,
                opts.crossing_decrease,
            );
            let target_ref = target.as_ref().map(|(name, g)| (*name, g));
            writeln!(
                out,
                "{}",
                json_result(&gc, &result, &terminal, target_ref, nodes, &opts, &steps)
            )
            .map_err(|e| e.to_string())?;
            if result == "replay_failed" {
                out.flush().map_err(|e| e.to_string())?;
                return Err(format!("line {}: internal path replay failed", i + 1));
            }
        }
        data_i += 1;
    }
    if row_indices
        .as_ref()
        .map(|rows| rows.len() != data_i)
        .unwrap_or(false)
    {
        return Err(format!(
            "{} has more entries than input rows",
            opts.row_indices.as_ref().unwrap().display()
        ));
    }
    Ok(())
}

fn main() {
    if let Err(e) = run() {
        eprintln!("gauss_trace: {e}");
        std::process::exit(2);
    }
}
