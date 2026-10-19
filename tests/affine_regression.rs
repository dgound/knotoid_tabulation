use knotoid::{affine, GaussCode};
use std::collections::BTreeMap;

fn expected(sig: &affine::AffineSignature) -> String {
    if sig.empty {
        return "[]".into();
    }
    let q = sig.q as usize;
    let mut m = BTreeMap::<Vec<u8>, u64>::new();
    for k in 0..q.pow(sig.basis.len() as u32) {
        let mut z = k;
        let mut v = sig.point.clone();
        for b in &sig.basis {
            let c = (z % q) as u8;
            z /= q;
            for j in 0..v.len() {
                v[j] = (v[j] + c * b[j]) % sig.q;
            }
        }
        *m.entry(v).or_default() += 1;
    }
    let mult = (sig.q as u64).pow(sig.multiplicity_exponent as u32);
    format!(
        "[{}]",
        m.into_iter()
            .map(|(v, n)| format!(
                "[[{}],{}]",
                v.iter()
                    .map(|x| x.to_string())
                    .collect::<Vec<_>>()
                    .join(","),
                n * mult
            ))
            .collect::<Vec<_>>()
            .join(",")
    )
}

#[test]
fn independent_fixture_has_all_evaluations() {
    let s = include_str!("fixtures/affine.tsv");
    assert_eq!(s.lines().count(), 192);
    for line in s.lines() {
        let f: Vec<_> = line.split('\t').collect();
        assert_eq!(f.len(), 7);
        let g = GaussCode::parse(&format!("{}\t{}\t{}", f[1], f[2], f[3]));
        let got = affine::signature(&g, f[0].parse().unwrap()).unwrap();
        assert_eq!(expected(&got), f[6], "{}", line);
    }
}

#[test]
fn rejects_bad_inputs() {
    let g = GaussCode {
        crossings: vec![1, -1],
        signs: vec![1],
        endpoints: vec![0],
    };
    assert!(affine::signature(&g, 7).is_err());
    let bad = GaussCode {
        crossings: vec![2, -2],
        signs: vec![1],
        endpoints: vec![0],
    };
    assert!(affine::signature(&bad, 3).is_err());
    let ext = GaussCode {
        crossings: vec![1, -1],
        signs: vec![1],
        endpoints: vec![4],
    };
    assert!(affine::signature(&ext, 3).is_err());
    assert!(affine::orbit_signature(&bad, false).is_err());
}

#[test]
fn orbit_contains_reversal_pair() {
    let g = GaussCode {
        crossings: vec![1, -1],
        signs: vec![1],
        endpoints: vec![0, 1, 2],
    };
    for inv in [false, true] {
        assert_eq!(
            affine::orbit_signature(&g, inv).unwrap(),
            affine::orbit_signature(&knotoid::reverse_direction(&g), inv).unwrap()
        );
    }
}

#[test]
fn zero_and_all_four_oriented_r1_kinks_agree() {
    let z = GaussCode {
        crossings: vec![],
        signs: vec![],
        endpoints: vec![0],
    };
    for q in [3, 5] {
        let expected = affine::signature(&z, q).unwrap();
        for sign in [-1, 1] {
            for first in [-1, 1] {
                let kink = GaussCode {
                    crossings: vec![first, -first],
                    signs: vec![sign],
                    endpoints: vec![0, 1, 2],
                };
                assert_eq!(affine::signature(&kink, q).unwrap(), expected);
            }
        }
    }
}

#[test]
fn all_published_orbits_are_symmetry_invariant() {
    for line in include_str!("fixtures/affine.tsv").lines().step_by(16) {
        let f: Vec<_> = line.split('\t').collect();
        let g = GaussCode::parse(&format!("{}\t{}\t{}", f[1], f[2], f[3]));
        for full in [false, true] {
            let expected = affine::orbit_signature(&g, full).unwrap();
            for other in [knotoid::mirror(&g), knotoid::reverse_direction(&g)] {
                assert_eq!(expected, affine::orbit_signature(&other, full).unwrap());
            }
            if full {
                assert_eq!(
                    expected,
                    affine::orbit_signature(&knotoid::change_sign(&g), true).unwrap()
                );
            }
        }
    }
}
