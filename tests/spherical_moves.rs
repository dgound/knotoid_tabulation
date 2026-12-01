use knotoid::sphere::{self, Move};
use knotoid::{build_pd, regions, GaussCode};

fn gc(code: &str) -> GaussCode {
    GaussCode::parse(code)
}

#[test]
fn planar_one_crossing_is_spherical_trivial() {
    let planar = gc("-1 1\t-\t1");
    let reduced = sphere::greedy_decreasing(&planar).unwrap();
    assert!(reduced.crossings.is_empty());
    assert_eq!(reduced.endpoints, [0]);
}

#[test]
fn canonicalization_ignores_arbitrary_auxiliary_face_and_transports_signs() {
    let a = GaussCode {
        crossings: vec![-1, 2, -3, 1, 3, -2],
        signs: vec![-1, 1, 1],
        endpoints: vec![0],
    };
    let b = GaussCode {
        crossings: vec![-2, 3, -1, 2, 1, -3],
        signs: vec![1, -1, 1],
        endpoints: vec![99, 100],
    };
    sphere::validate(&a).expect("fixture must be a spherical code");
    sphere::validate(&b).expect("relabeling preserves spherical realizability");
    let ca = sphere::canonical(&a);
    let cb = sphere::canonical(&b);
    assert_eq!(ca, cb);
    assert_eq!(ca.crossings, [-1, 2, -3, 1, 3, -2]);
    assert_eq!(ca.signs, [-1, 1, 1]);
    assert!(sphere::validate(&gc("1 2 -1\t++\t0")).is_err());
}

#[test]
fn spherical_ri_round_trips_on_both_end_arcs() {
    let base = gc("-1 2 1 -2\t--\t0");
    let base = sphere::canonical(&base);
    for arc in [0, base.crossings.len() as i32] {
        let added = sphere::apply_move(
            &base,
            &Move::AddR1 {
                arc,
                sign: -1,
                over: 0,
            },
        );
        let restored = sphere::search_r1(&added)
            .into_iter()
            .map(|label| sphere::remove_r1(&added, label))
            .find(|g| *g == base);
        assert_eq!(restored, Some(base.clone()), "arc={arc}");
    }
}

#[test]
fn spherical_rii_round_trips() {
    let source = sphere::canonical(&gc("-1 2 1 -2\t--\t0"));
    let restored = sphere::enumerate_moves(&source, 4)
        .into_iter()
        .filter(|m| matches!(m, Move::AddR2 { .. }))
        .map(|add| sphere::apply_move(&source, &add))
        .find_map(|added| {
            sphere::search_r2(&added)
                .into_iter()
                .map(|site| {
                    sphere::remove_r2(&added, &site, &regions(&build_pd(&added)), &Vec::new())
                })
                .find(|g| *g == source)
        });
    assert_eq!(restored, Some(source));
}

#[test]
fn spherical_riii_has_an_inverse_move() {
    let source = sphere::canonical(&gc("-1 -2 -3 1 4 3 5 -5 2 -4\t--++-\t7"));
    let regs = regions(&build_pd(&source));
    let (sites, triangles) = sphere::search_r3(&source, &regs);
    let inverse_found = sites.into_iter().zip(triangles).any(|(where_, triangle)| {
        let moved = sphere::apply_move(&source, &Move::R3 { where_, triangle });
        let moved_regs = regions(&build_pd(&moved));
        let (backs, back_triangles) = sphere::search_r3(&moved, &moved_regs);
        backs
            .into_iter()
            .zip(back_triangles)
            .any(|(where_, triangle)| {
                sphere::apply_move(&moved, &Move::R3 { where_, triangle }) == source
            })
    });
    assert!(
        inverse_found,
        "expected an RIII move and inverse on the fixture"
    );
}

#[test]
fn all_eight_symmetry_images_are_independent_of_auxiliary_face() {
    let a = gc("-1 2 1 -2\t--\t0 1 2 3 4");
    let b = gc("-1 2 1 -2\t--\t4 6");
    let x = sphere::symmetry_images(&a, true);
    let y = sphere::symmetry_images(&b, true);
    assert_eq!(x.len(), 8);
    assert_eq!(x, y);
    assert!(x
        .iter()
        .all(|(_, g)| g.endpoints == sphere::canonical(g).endpoints));
}

// Run with `cargo test --test spherical_moves emit_small_sphere_move_audit --
// --ignored --nocapture`. Rows give source, signs, Rust move, target, signs;
// the last columns are directly usable for an independent polynomial check.
#[test]
#[ignore]
fn emit_small_sphere_move_audit() {
    use std::collections::BTreeSet;
    fn permutations(values: &mut [i32], at: usize, out: &mut Vec<Vec<i32>>) {
        if at == values.len() {
            out.push(values.to_vec());
            return;
        }
        for i in at..values.len() {
            values.swap(at, i);
            permutations(values, at + 1, out);
            values.swap(at, i);
        }
    }
    fn sign_strings(n: usize) -> Vec<Vec<i32>> {
        (0..(1usize << n))
            .map(|mask| {
                (0..n)
                    .map(|i| if mask & (1 << i) == 0 { -1 } else { 1 })
                    .collect()
            })
            .collect()
    }
    fn signs(values: &[i32]) -> String {
        values
            .iter()
            .map(|x| if *x > 0 { '+' } else { '-' })
            .collect()
    }
    fn visits(values: &[i32]) -> String {
        values
            .iter()
            .map(i32::to_string)
            .collect::<Vec<_>>()
            .join(" ")
    }
    let mut emitted = BTreeSet::new();
    let mut sources = BTreeSet::new();
    println!("source_visits\tsource_signs\tmove\ttarget_visits\ttarget_signs");
    for n in 1..=3 {
        let mut values = (1..=n as i32).flat_map(|k| [k, -k]).collect::<Vec<_>>();
        let mut words = Vec::new();
        permutations(&mut values, 0, &mut words);
        for word in words {
            for crossing_signs in sign_strings(n) {
                let raw = GaussCode {
                    crossings: word.clone(),
                    signs: crossing_signs,
                    endpoints: vec![0],
                };
                if sphere::validate(&raw).is_err() {
                    continue;
                }
                let source = sphere::canonical(&raw);
                let source_key = format!("{}\t{}", visits(&source.crossings), signs(&source.signs));
                if !sources.insert(source_key) {
                    continue;
                }
                for movement in sphere::enumerate_moves(&source, n + 2) {
                    let target = sphere::apply_move(&source, &movement);
                    sphere::validate(&target)
                        .expect("every emitted move preserves a spherical diagram");
                    let row = format!(
                        "{}\t{}\t{:?}\t{}\t{}",
                        visits(&source.crossings),
                        signs(&source.signs),
                        movement,
                        visits(&target.crossings),
                        signs(&target.signs)
                    );
                    emitted.insert(row);
                }
            }
        }
    }
    for row in emitted {
        println!("{row}");
    }
}
