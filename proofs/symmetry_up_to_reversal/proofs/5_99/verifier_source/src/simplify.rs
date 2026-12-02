//! Deterministic greedy reduction by strictly decreasing planar R1/R2 moves.
use crate::{
    build_pd, regions, remove_r1, remove_r2, search_r1, search_r2, sign_outside, GaussCode,
};

/// Repeatedly take the first sorted legal R1 move, otherwise the first sorted
/// legal R2 move, preserving the designated planar exterior region.
pub fn greedy_decreasing(gc: &GaussCode) -> Result<GaussCode, String> {
    let mut current = gc.clone();
    loop {
        if current.crossings.is_empty() {
            if current.signs.is_empty() && current.endpoints == [0] {
                return Ok(current);
            }
            return Err("invalid crossing-free Gauss code".into());
        }
        let pd = build_pd(&current);
        let regs = regions(&pd);
        if regs.is_empty() {
            return Err("invalid planar diagram".into());
        }
        if sign_outside(&current, &regs).is_empty() {
            return Err("exterior arcs do not identify a planar region".into());
        }
        let mut r1 = search_r1(&current, &regs);
        r1.sort_unstable();
        let next = if let Some(label) = r1.first() {
            remove_r1(&current, *label)
        } else {
            let mut r2 = search_r2(&current, &[], &regs);
            r2.sort_unstable();
            if let Some(m) = r2.first() {
                let outside = sign_outside(&current, &regs);
                remove_r2(&current, m, &regs, &outside)
            } else {
                return Ok(current);
            }
        };
        if next.crossings.len() >= current.crossings.len() {
            return Err("decreasing move did not lower crossing count".into());
        }
        current = next;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn composite_bug_reduces_to_empty() {
        let gc = GaussCode::parse("-1 -2 2 3 -3 1\t-+-\t0 1 2 3 4 5 6");
        assert_eq!(greedy_decreasing(&gc).unwrap().format(), "empty_diagram");
    }
    #[test]
    fn trivial_one_crossing_orientations_reduce_to_empty() {
        for code in [
            "-1 1\t+\t0 1 2",
            "-1 1\t-\t0 1 2",
            "1 -1\t+\t0 1 2",
            "1 -1\t-\t0 1 2",
        ] {
            assert_eq!(
                greedy_decreasing(&GaussCode::parse(code)).unwrap().format(),
                "empty_diagram",
                "{code}"
            );
        }
    }
    #[test]
    fn essential_planar_one_crossing_is_retained() {
        let gc = GaussCode::parse("-1 1\t-\t1");
        assert!(!greedy_decreasing(&gc).unwrap().crossings.is_empty());
    }

    #[test]
    fn legal_planar_r2_pair_reduces() {
        use crate::{remove_r1, search_r2};
        let symbols = [1, -1, 2, -2];
        let mut fixture = None;
        'search: for a in 0..4 {
            for b in 0..4 { if b == a { continue; }
                for c in 0..4 { if c == a || c == b { continue; }
                    let d = 6 - a - b - c;
                    let word = [symbols[a], symbols[b], symbols[c], symbols[d]];
                    for signs in [[1, 1], [1, -1], [-1, 1], [-1, -1]] {
                        let mut base = GaussCode { crossings: word.to_vec(), signs: signs.to_vec(), endpoints: vec![] };
                        let regs = regions(&build_pd(&base));
                        for reg in &regs {
                            base.endpoints = reg.iter().map(|x| x.0).collect();
                            base.endpoints.sort_unstable(); base.endpoints.dedup();
                            let loops = search_r1(&base, &regs);
                            if loops.is_empty() && !search_r2(&base, &loops, &regs).is_empty() {
                                fixture = Some(base.clone()); break 'search;
                            }
                        }
                    }
                }
            }
        }
        let reduced = greedy_decreasing(&fixture.expect("planar RII fixture exists")).unwrap();
        assert_eq!(reduced.format(), "empty_diagram");
    }
}
