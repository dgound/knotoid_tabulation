//! Deterministic, bounded local move-template reductions.
//!
//! This module searches only the explicitly listed short templates. Exhausting
//! them says nothing about other Reidemeister paths or equivalence.

use crate::{
    add_r1, add_r2, apply_r3, build_pd, change_sign, compare_gc, find_r3, mir_sym, mirror, regions,
    remove_r1, remove_r2, reverse_direction, search_r1, search_r2, sign_outside, GaussCode, Region,
};
use std::time::Instant;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum RuleMove {
    RemoveR1 {
        label: i32,
    },
    RemoveR2 {
        site: [i32; 4],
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
    R3 {
        where_: Vec<[i32; 2]>,
        triangle: Region,
    },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RuleStep {
    pub before: GaussCode,
    pub movement: RuleMove,
    pub after: GaussCode,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum RulesOutcome {
    Reduced {
        target: GaussCode,
        target_transform: &'static str,
        template: &'static str,
        steps: Vec<RuleStep>,
    },
    /// All configured templates were searched completely without success.
    NoTemplateMatch,
    /// There was another legal candidate to examine after the application cap.
    ApplicationBudgetExceeded,
    TimeBudgetExceeded,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RulesResult {
    pub outcome: RulesOutcome,
    /// Candidate applications, including rejected additions and inverse trials.
    pub applications: usize,
}

#[derive(Clone, Copy, Debug)]
enum Kind {
    RemoveR1,
    RemoveR2,
    R3,
    AddR1,
    AddR2,
}

#[derive(Clone, Copy)]
struct Template {
    name: &'static str,
    kinds: &'static [Kind],
}

const R1: &[Kind] = &[Kind::RemoveR1];
const R2: &[Kind] = &[Kind::RemoveR2];
const R3_ONLY: &[Kind] = &[Kind::R3];
const R3_R1: &[Kind] = &[Kind::R3, Kind::RemoveR1];
const R3_R2: &[Kind] = &[Kind::R3, Kind::RemoveR2];
const R3_R3_R1: &[Kind] = &[Kind::R3, Kind::R3, Kind::RemoveR1];
const R3_R3_R2: &[Kind] = &[Kind::R3, Kind::R3, Kind::RemoveR2];
const ADD_R1_R2: &[Kind] = &[Kind::AddR1, Kind::RemoveR2];
const ADD_R2_R2: &[Kind] = &[Kind::AddR2, Kind::RemoveR2];
const ADD_R1_R3_R1: &[Kind] = &[Kind::AddR1, Kind::R3, Kind::RemoveR1];
const ADD_R1_R3_R2: &[Kind] = &[Kind::AddR1, Kind::R3, Kind::RemoveR2];
const ADD_R2_R3_R2: &[Kind] = &[Kind::AddR2, Kind::R3, Kind::RemoveR2];
const TEMPLATES: &[Template] = &[
    Template {
        name: "remove_r1",
        kinds: R1,
    },
    Template {
        name: "remove_r2",
        kinds: R2,
    },
    Template {
        name: "r3",
        kinds: R3_ONLY,
    },
    Template {
        name: "r3,remove_r1",
        kinds: R3_R1,
    },
    Template {
        name: "r3,remove_r2",
        kinds: R3_R2,
    },
    Template {
        name: "r3,r3,remove_r1",
        kinds: R3_R3_R1,
    },
    Template {
        name: "r3,r3,remove_r2",
        kinds: R3_R3_R2,
    },
    Template {
        name: "add_r1,remove_r2",
        kinds: ADD_R1_R2,
    },
    Template {
        name: "add_r2,remove_r2",
        kinds: ADD_R2_R2,
    },
    Template {
        name: "add_r1,r3,remove_r1",
        kinds: ADD_R1_R3_R1,
    },
    Template {
        name: "add_r1,r3,remove_r2",
        kinds: ADD_R1_R3_R2,
    },
    Template {
        name: "add_r2,r3,remove_r2",
        kinds: ADD_R2_R3_R2,
    },
];

fn expired(deadline: Option<Instant>) -> bool {
    deadline.map(|d| Instant::now() >= d).unwrap_or(false)
}

/// Same bounded triangle guard as the standalone trace tool. In particular,
/// the selected triangular face must be a bounded face and may not run through
/// either endpoint.
fn triangles_are_safe(gc: &GaussCode, triangle: &Region) -> bool {
    if triangle.len() != 3
        || triangle
            .iter()
            .any(|(arc, _)| *arc <= 0 || *arc >= gc.crossings.len() as i32)
    {
        return false;
    }
    let arc_set: std::collections::HashSet<i32> = triangle.iter().map(|x| x.0).collect();
    if arc_set.len() != 3 || arc_set == gc.endpoints.iter().copied().collect() {
        return false;
    }
    let visit_positions: std::collections::HashSet<i32> = triangle
        .iter()
        .flat_map(|(arc, _)| [arc - 1, *arc])
        .collect();
    if visit_positions.len() != 6 {
        return false;
    }
    let labels: std::collections::HashSet<i32> = triangle
        .iter()
        .map(|(arc, _)| gc.crossings[*arc as usize - 1].abs())
        .collect();
    if labels.len() != 3 {
        return false;
    }
    // The six edge endpoints must form three vertices, each of degree two.
    let mut vertex_degree = std::collections::HashMap::<i32, usize>::new();
    for position in visit_positions {
        *vertex_degree
            .entry(gc.crossings[position as usize].abs())
            .or_default() += 1;
    }
    if vertex_degree.len() != 3 || vertex_degree.values().any(|&degree| degree != 2) {
        return false;
    }
    let (mut pp, mut mm, mut mixed) = (false, false, false);
    for &(arc, _) in triangle {
        let a = gc.crossings[arc as usize - 1].signum();
        let b = gc.crossings[arc as usize].signum();
        if a == 1 && b == 1 {
            pp = true;
        } else if a == -1 && b == -1 {
            mm = true;
        } else {
            mixed = true;
        }
    }
    pp && mm && mixed
}

fn sites(
    gc: &GaussCode,
    kind: Kind,
    deadline: Option<Instant>,
) -> Result<Vec<RuleMove>, RulesOutcome> {
    if expired(deadline) {
        return Err(RulesOutcome::TimeBudgetExceeded);
    }
    let pd = build_pd(gc);
    let regs = regions(&pd);
    let mut out = Vec::new();
    match kind {
        Kind::RemoveR1 => {
            for label in search_r1(gc, &regs) {
                if expired(deadline) {
                    return Err(RulesOutcome::TimeBudgetExceeded);
                }
                out.push(RuleMove::RemoveR1 { label });
            }
        }
        Kind::RemoveR2 => {
            let loops = search_r1(gc, &regs);
            for site in search_r2(gc, &loops, &regs) {
                if expired(deadline) {
                    return Err(RulesOutcome::TimeBudgetExceeded);
                }
                if safe_r2_site(gc, &site, &regs) {
                    out.push(RuleMove::RemoveR2 { site });
                }
            }
        }
        Kind::R3 => {
            let (sites, triangles) = find_r3(gc, &regs);
            for (where_, triangle) in sites.into_iter().zip(triangles) {
                if expired(deadline) {
                    return Err(RulesOutcome::TimeBudgetExceeded);
                }
                if triangles_are_safe(gc, &triangle) {
                    out.push(RuleMove::R3 { where_, triangle });
                }
            }
        }
        Kind::AddR1 => {
            for arc in 0..=gc.crossings.len() as i32 {
                for sign in [-1, 1] {
                    for over in [0, 1] {
                        if expired(deadline) {
                            return Err(RulesOutcome::TimeBudgetExceeded);
                        }
                        out.push(RuleMove::AddR1 { arc, sign, over });
                    }
                }
            }
        }
        Kind::AddR2 => {
            if !gc.crossings.is_empty() {
                for region in &regs {
                    for i in 0..region.len() {
                        for j in i + 1..region.len() {
                            let a = region[i];
                            let b = region[j];
                            if a.0 == b.0 && a.1 == b.1 {
                                continue;
                            }
                            for over in [0, 1] {
                                for side in [0, 1] {
                                    if expired(deadline) {
                                        return Err(RulesOutcome::TimeBudgetExceeded);
                                    }
                                    out.push(RuleMove::AddR2 {
                                        a,
                                        b,
                                        over,
                                        region: side,
                                    });
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    Ok(out)
}

fn safe_r2_site(gc: &GaussCode, site: &[i32; 4], regs: &[Region]) -> bool {
    let positions: std::collections::HashSet<i32> = site.iter().copied().collect();
    if positions.len() != 4
        || site
            .iter()
            .any(|&p| p < 0 || p as usize >= gc.crossings.len())
    {
        return false;
    }
    let (x, y) = (
        gc.crossings[site[0] as usize],
        gc.crossings[site[1] as usize],
    );
    if x == 0 || y == 0 {
        return false;
    }
    let opposite_crossing_signs = match (
        gc.signs.get(x.abs() as usize - 1),
        gc.signs.get(y.abs() as usize - 1),
    ) {
        (Some(sx), Some(sy)) => *sx == -*sy,
        _ => false,
    };
    if x.abs() == y.abs()
        || x.signum() != y.signum()
        || gc.crossings[site[2] as usize] != -x
        || gc.crossings[site[3] as usize] != -y
        || site[1] != site[0] + 1
        || (site[3] - site[2]).abs() != 1
        || !opposite_crossing_signs
    {
        return false;
    }
    let bigon_arcs: std::collections::HashSet<i32> =
        [site[1], site[2].max(site[3])].into_iter().collect();
    if bigon_arcs.len() != 2
        || bigon_arcs == gc.endpoints.iter().copied().collect()
        || bigon_arcs
            .iter()
            .any(|&arc| arc <= 0 || arc >= gc.crossings.len() as i32)
    {
        return false;
    }
    regs.iter().any(|face| {
        face.len() == 2
            && face
                .iter()
                .map(|entry| entry.0)
                .collect::<std::collections::HashSet<_>>()
                == bigon_arcs
    })
}

fn count_application(applications: &mut usize, limit: usize) -> Result<(), RulesOutcome> {
    if *applications >= limit {
        return Err(RulesOutcome::ApplicationBudgetExceeded);
    }
    *applications += 1;
    Ok(())
}

fn apply_site(
    gc: &GaussCode,
    movement: &RuleMove,
    max_crossings: usize,
    max_applications: usize,
    applications: &mut usize,
    deadline: Option<Instant>,
) -> Result<Option<GaussCode>, RulesOutcome> {
    if expired(deadline) {
        return Err(RulesOutcome::TimeBudgetExceeded);
    }
    let added_crossings = match movement {
        RuleMove::AddR1 { .. } => 1,
        RuleMove::AddR2 { .. } => 2,
        _ => 0,
    };
    if gc.signs.len().saturating_add(added_crossings) > max_crossings {
        return Ok(None);
    }
    count_application(applications, max_applications)?;
    let after = match movement {
        RuleMove::RemoveR1 { label } => remove_r1(gc, *label),
        RuleMove::RemoveR2 { site } => {
            let regs = regions(&build_pd(gc));
            let outside = sign_outside(gc, &regs);
            remove_r2(gc, site, &regs, &outside)
        }
        RuleMove::R3 { where_, triangle } => {
            let regs = regions(&build_pd(gc));
            apply_r3(gc, where_, triangle, &regs)
        }
        RuleMove::AddR1 { arc, sign, over } => {
            if gc.crossings.is_empty() {
                return Ok(None);
            }
            let regs = regions(&build_pd(gc));
            let added = add_r1(gc, &regs, (*arc, 1), *sign, *over);
            if added == *gc {
                return Ok(None);
            }
            if !has_inverse_r1(&added, gc, max_applications, applications, deadline)? {
                return Ok(None);
            }
            added
        }
        RuleMove::AddR2 { a, b, over, region } => {
            if gc.crossings.is_empty() {
                return Ok(None);
            }
            let regs = regions(&build_pd(gc));
            let outside = sign_outside(gc, &regs);
            let added = add_r2(gc, &outside, a.0, a.1, b.0, b.1, *over, *region);
            if added == *gc {
                return Ok(None);
            }
            if !has_inverse_r2(&added, gc, max_applications, applications, deadline)? {
                return Ok(None);
            }
            added
        }
    };
    Ok(Some(after))
}

fn has_inverse_r1(
    after: &GaussCode,
    before: &GaussCode,
    max_applications: usize,
    applications: &mut usize,
    deadline: Option<Instant>,
) -> Result<bool, RulesOutcome> {
    let regs = regions(&build_pd(after));
    for label in search_r1(after, &regs) {
        if expired(deadline) {
            return Err(RulesOutcome::TimeBudgetExceeded);
        }
        count_application(applications, max_applications)?;
        if remove_r1(after, label) == *before {
            return Ok(true);
        }
    }
    Ok(false)
}

fn has_inverse_r2(
    after: &GaussCode,
    before: &GaussCode,
    max_applications: usize,
    applications: &mut usize,
    deadline: Option<Instant>,
) -> Result<bool, RulesOutcome> {
    let regs = regions(&build_pd(after));
    let loops = search_r1(after, &regs);
    let outside = sign_outside(after, &regs);
    for site in search_r2(after, &loops, &regs) {
        if expired(deadline) {
            return Err(RulesOutcome::TimeBudgetExceeded);
        }
        if !safe_r2_site(after, &site, &regs) {
            continue;
        }
        count_application(applications, max_applications)?;
        if remove_r2(after, &site, &regs, &outside) == *before {
            return Ok(true);
        }
    }
    Ok(false)
}

fn reducing_image(
    candidate: &GaussCode,
    original: &GaussCode,
    involution: bool,
) -> Option<(GaussCode, &'static str)> {
    let mut images = vec![
        ("identity", candidate.clone()),
        ("mirror", mirror(candidate)),
        ("reverse", reverse_direction(candidate)),
        ("reverse_mirror", reverse_direction(&mirror(candidate))),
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
        .find(|(_, image)| compare_gc(image, original) == 1)
        .map(|(name, image)| (image, name))
}

struct Search<'a> {
    original: &'a GaussCode,
    max_crossings: usize,
    max_applications: usize,
    involution: bool,
    deadline: Option<Instant>,
    applications: usize,
    found: Option<(GaussCode, &'static str, Vec<RuleStep>)>,
    stopped: Option<RulesOutcome>,
    selected_template: Option<&'static str>,
}

impl Search<'_> {
    fn descend(
        &mut self,
        gc: &GaussCode,
        template: &'static str,
        kinds: &[Kind],
        depth: usize,
        path: &mut Vec<RuleStep>,
    ) {
        if self.stopped.is_some() || self.found.is_some() {
            return;
        }
        if expired(self.deadline) {
            self.stopped = Some(RulesOutcome::TimeBudgetExceeded);
            return;
        }
        if depth == kinds.len() {
            if let Some((target, transform)) = reducing_image(gc, self.original, self.involution) {
                self.found = Some((target, transform, path.clone()));
                self.selected_template = Some(template);
            }
            return;
        }
        let options = match sites(gc, kinds[depth], self.deadline) {
            Ok(options) => options,
            Err(outcome) => {
                self.stopped = Some(outcome);
                return;
            }
        };
        for movement in options {
            if expired(self.deadline) {
                self.stopped = Some(RulesOutcome::TimeBudgetExceeded);
                return;
            }
            let after = match apply_site(
                gc,
                &movement,
                self.max_crossings,
                self.max_applications,
                &mut self.applications,
                self.deadline,
            ) {
                Ok(Some(after)) => after,
                Ok(None) => continue,
                Err(outcome) => {
                    self.stopped = Some(outcome);
                    return;
                }
            };
            path.push(RuleStep {
                before: gc.clone(),
                movement,
                after: after.clone(),
            });
            self.descend(&after, template, kinds, depth + 1, path);
            path.pop();
            if self.stopped.is_some() || self.found.is_some() {
                return;
            }
        }
    }
}

/// Search the fixed local templates in stable order. `gc` must be a valid,
/// normalized planar Gauss code with a unique traced designated exterior face;
/// callers validate this precondition. `max_crossings` is an absolute cap on
/// every intermediate diagram, raised to at least the input crossing count.
/// `max_applications` counts candidates across all templates and branches,
/// including rejected additions and inverse trials. A bounded miss says
/// neither that a reduction exists nor that the input is irreducible.
pub fn run_rules(
    gc: &GaussCode,
    max_crossings: usize,
    max_applications: usize,
    involution: bool,
    deadline: Option<Instant>,
) -> RulesResult {
    let max_crossings = max_crossings.max(gc.signs.len());
    let mut search = Search {
        original: gc,
        max_crossings,
        max_applications,
        involution,
        deadline,
        applications: 0,
        found: None,
        stopped: None,
        selected_template: None,
    };
    if expired(deadline) {
        return RulesResult {
            outcome: RulesOutcome::TimeBudgetExceeded,
            applications: 0,
        };
    }
    for template in TEMPLATES {
        let mut path = Vec::new();
        search.descend(gc, template.name, template.kinds, 0, &mut path);
        if search.found.is_some() || search.stopped.is_some() {
            break;
        }
    }
    let outcome = if let Some((target, target_transform, steps)) = search.found {
        let template = search
            .selected_template
            .expect("successful template recorded");
        RulesOutcome::Reduced {
            target,
            target_transform,
            template,
            steps,
        }
    } else {
        search.stopped.unwrap_or(RulesOutcome::NoTemplateMatch)
    };
    RulesResult {
        outcome,
        applications: search.applications,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn one_crossing() -> GaussCode {
        GaussCode::parse("1 -1\t+\t0 1 2")
    }

    #[test]
    fn finds_and_traces_a_single_r1_reduction() {
        let gc = one_crossing();
        let result = run_rules(&gc, 1, 32, false, None);
        assert_eq!(result, run_rules(&gc, 1, 32, false, None));
        match result.outcome {
            RulesOutcome::Reduced {
                target,
                template,
                steps,
                ..
            } => {
                assert_eq!(template, "remove_r1");
                assert_eq!(target, GaussCode::parse("\t\t0"));
                assert_eq!(steps.len(), 1);
                assert_eq!(steps[0].before, gc);
                assert!(matches!(steps[0].movement, RuleMove::RemoveR1 { .. }));
                assert_eq!(steps[0].after, target);
            }
            other => panic!("expected a one-step reduction, got {other:?}"),
        }
    }

    #[test]
    fn application_budget_is_inconclusive_before_first_site() {
        let result = run_rules(&one_crossing(), 1, 0, false, None);
        assert_eq!(result.applications, 0);
        assert_eq!(result.outcome, RulesOutcome::ApplicationBudgetExceeded);
    }

    #[test]
    fn finds_the_verified_r3_then_r2_reduction() {
        let gc = GaussCode::parse("-1 -2 -3 1 4 3 5 -5 2 -4\t--++-\t7");
        let result = run_rules(&gc, 5, 20_000, false, None);
        assert_eq!(result, run_rules(&gc, 5, 20_000, false, None));
        match result.outcome {
            RulesOutcome::Reduced {
                target,
                template,
                steps,
                ..
            } => {
                assert_eq!(template, "r3,remove_r2");
                assert_eq!(steps.len(), 2);
                assert_eq!(steps[0].before, gc);
                assert_eq!(steps[0].after, steps[1].before);
                assert_eq!(steps[1].after, target);
                assert_eq!(target.signs.len(), 3);
            }
            other => panic!("expected the R3/R2 reduction, got {other:?}"),
        }
    }

    #[test]
    fn finds_the_fixed_order_core8_r2_r3_r2_benchmark_hit() {
        let gc = GaussCode::parse("-1 -2 -3 4 2 -5 6 5 1 -4 3 -6\t-+++++\t2 4 10");
        let result = run_rules(&gc, 12, 5_000, true, None);
        assert_eq!(result, run_rules(&gc, 12, 5_000, true, None));
        assert_eq!(result.applications, 1_340);
        match result.outcome {
            RulesOutcome::Reduced {
                target,
                target_transform,
                template,
                steps,
            } => {
                assert_eq!(template, "add_r2,r3,remove_r2");
                assert_eq!(target_transform, "identity");
                assert_eq!(steps.len(), 3);
                assert_eq!(steps[0].before, gc);
                assert_eq!(steps[0].after, steps[1].before);
                assert_eq!(steps[1].after, steps[2].before);
                assert_eq!(steps[2].after, target);
                assert_eq!(
                    target,
                    GaussCode::parse("-1 -2 -3 1 4 -5 6 5 -4 2 3 -6\t+-++++\t2 10")
                );
                assert_eq!(
                    steps[0].movement,
                    RuleMove::AddR2 {
                        a: (5, 1),
                        b: (8, 1),
                        over: 1,
                        region: 0,
                    }
                );
                assert_eq!(
                    steps[1].movement,
                    RuleMove::R3 {
                        where_: vec![[-1, -2], [2, 5], [-5, 1]],
                        triangle: vec![(1, 1), (5, 1), (12, 1)],
                    }
                );
                assert_eq!(
                    steps[2].movement,
                    RuleMove::RemoveR2 {
                        site: [3, 4, 13, 12]
                    }
                );
            }
            other => panic!("expected the benchmark rule hit, got {other:?}"),
        }
    }

    #[test]
    fn replays_a_verified_add_r1_r3_r2_window_with_legal_inverses() {
        let gc = GaussCode {
            crossings: vec![
                -1, 2, 3, 4, 5, 6, 1, 7, -8, -2, -9, -10, -5, -6, 9, -3, 8, -11, 11, -7, -4, 10,
            ],
            signs: vec![-1, -1, 1, -1, 1, -1, 1, 1, -1, 1, 1],
            endpoints: vec![5, 13],
        };
        let mut applications = 0;
        let add = RuleMove::AddR1 {
            arc: 17,
            sign: 1,
            over: 1,
        };
        let after_add = apply_site(&gc, &add, 12, 100_000, &mut applications, None)
            .unwrap()
            .expect("the recorded R1 addition is reversible");
        let (r3_sites, triangles) = find_r3(&after_add, &regions(&build_pd(&after_add)));
        let where_ = vec![[2, 3], [-8, -2], [-3, 8]];
        let triangle = vec![(2, -1), (9, -1), (16, -1)];
        assert!(r3_sites
            .iter()
            .zip(&triangles)
            .any(|(site, face)| site == &where_ && face == &triangle));
        let after_r3 = apply_site(
            &after_add,
            &RuleMove::R3 { where_, triangle },
            12,
            100_000,
            &mut applications,
            None,
        )
        .unwrap()
        .expect("the recorded R3 move is a legal bounded-face move");
        let r2 = RuleMove::RemoveR2 {
            site: [9, 10, 15, 14],
        };
        assert!(sites(&after_r3, Kind::RemoveR2, None)
            .unwrap()
            .contains(&r2));
        let target = apply_site(&after_r3, &r2, 12, 100_000, &mut applications, None)
            .unwrap()
            .expect("the recorded R2 deletion is legal");
        assert_eq!(target.signs.len(), 10);

        let mut search = Search {
            original: &gc,
            max_crossings: 12,
            max_applications: 100_000,
            involution: false,
            deadline: None,
            applications: 0,
            found: None,
            stopped: None,
            selected_template: None,
        };
        search.descend(&gc, "add_r1,r3,remove_r2", ADD_R1_R3_R2, 0, &mut Vec::new());
        let found = search
            .found
            .clone()
            .expect("template DFS finds the verified window");
        let (_, _, path) = &found;
        assert_eq!(path.len(), 3);
        let mut at_budget = Search {
            original: &gc,
            max_crossings: 12,
            max_applications: search.applications,
            involution: false,
            deadline: None,
            applications: 0,
            found: None,
            stopped: None,
            selected_template: None,
        };
        at_budget.descend(&gc, "add_r1,r3,remove_r2", ADD_R1_R3_R2, 0, &mut Vec::new());
        assert_eq!(at_budget.found, Some(found));
        assert_eq!(at_budget.applications, search.applications);
    }

    #[test]
    fn empty_input_finishes_without_template_match() {
        let empty = GaussCode::parse("\t\t0");
        let result = run_rules(&empty, 0, 32, false, None);
        assert_eq!(result.applications, 0);
        assert_eq!(result.outcome, RulesOutcome::NoTemplateMatch);
    }

    #[test]
    fn expired_deadline_is_reported_without_search() {
        let result = run_rules(
            &one_crossing(),
            1,
            32,
            false,
            Some(Instant::now() - std::time::Duration::from_secs(1)),
        );
        assert_eq!(result.applications, 0);
        assert_eq!(result.outcome, RulesOutcome::TimeBudgetExceeded);
    }
}
