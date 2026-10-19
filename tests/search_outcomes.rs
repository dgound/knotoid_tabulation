use knotoid::{search_deterministic, search_random, GaussCode, Rng, SearchOutcome};
use std::time::{Duration, Instant};

fn empty() -> GaussCode {
    GaussCode {
        crossings: vec![],
        signs: vec![],
        endpoints: vec![0],
    }
}

#[test]
fn zero_crossing_searches_do_not_panic() {
    let g = empty();
    let mut r = Rng::new(1);
    assert!(matches!(
        search_random(&g, 0, 4, &mut r, false, None).outcome,
        SearchOutcome::RandomBudgetExhausted | SearchOutcome::BoundedGraphExhausted
    ));
    assert!(matches!(
        search_deterministic(&g, 0, 4, false, None).outcome,
        SearchOutcome::BoundedGraphExhausted
    ));
}

#[test]
fn node_budget_is_distinct() {
    assert!(matches!(
        search_deterministic(&empty(), 0, 0, false, None).outcome,
        SearchOutcome::NodeBudgetExceeded
    ));
}

#[test]
fn expired_deadline_is_reported() {
    let d = Some(Instant::now() - Duration::from_secs(1));
    let mut r = Rng::new(2);
    assert!(matches!(
        search_random(&empty(), 0, 2, &mut r, false, d).outcome,
        SearchOutcome::TimeBudgetExceeded
    ));
    assert!(matches!(
        search_deterministic(&empty(), 0, 2, false, d).outcome,
        SearchOutcome::TimeBudgetExceeded
    ));
}

#[test]
fn r1_reduction_returns_target() {
    let g = GaussCode {
        crossings: vec![-1, 1],
        signs: vec![-1],
        endpoints: vec![0, 1, 2],
    };
    let r = search_deterministic(&g, 0, 100, false, None);
    match r.outcome {
        SearchOutcome::Reduced { target } => assert!(knotoid::compare_gc(&target, &g) == 1),
        other => panic!("unexpected outcome: {:?}", other),
    }
}

#[test]
fn zero_extra_forbids_additions() {
    let r = search_deterministic(&empty(), 0, 100, false, None);
    assert!(matches!(r.outcome, SearchOutcome::BoundedGraphExhausted));
}

#[test]
fn extra_cap_changes_bounded_search() {
    // Exterior is the monogon, so its crossing cannot be removed by R1.
    let g = GaussCode {
        crossings: vec![-1, 1],
        signs: vec![-1],
        endpoints: vec![1],
    };
    assert!(matches!(
        search_deterministic(&g, 0, 100, false, None).outcome,
        SearchOutcome::BoundedGraphExhausted
    ));
    assert!(matches!(
        search_deterministic(&g, 1, 1, false, None).outcome,
        SearchOutcome::NodeBudgetExceeded
    ));
    let mut rng = Rng::new(9);
    assert!(matches!(
        search_random(&g, 1, 100, &mut rng, false, None).outcome,
        SearchOutcome::RandomBudgetExhausted
    ));
}

#[test]
fn symmetry_is_checked_before_node_budget() {
    let g = GaussCode {
        crossings: vec![1, -1],
        signs: vec![1],
        endpoints: vec![0, 1, 2],
    };
    let r = search_deterministic(&g, 0, 0, false, None);
    match r.outcome {
        SearchOutcome::Reduced { target } => assert_eq!(knotoid::compare_gc(&target, &g), 1),
        other => panic!("unexpected outcome: {:?}", other),
    }
}
