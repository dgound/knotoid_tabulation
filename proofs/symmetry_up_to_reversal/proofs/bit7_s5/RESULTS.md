# Bit-7 H-graph screen and exterior transport

**Final root review passed.** The 36 planar cases are confirmed not to be rotatable even up to reversal. No manuscript, catalogue, or maintained-repository classification labels were changed.

## Result

The pinned 36-case batch has 36 complete S5 profile mismatches under bit 7 (reverse-rotation). The independently extracted exact bit-7 targets reproduce the predicted profile permutation in all 36 cases. Independent alternate-generator recounts agree in all 36 cases. S3/S4 regression checks passed on positive controls 4_93, 5_100, and 5_99.

The separate transport of supplied spherical chains produced **0 planar connections**: 35 paths were blocked and one reached a terminal exterior mismatch (5_791). Those outcomes are path-specific and are not used as negative proofs. The bit-7 conclusion comes from complete S5 profile mismatches. Combined with the prior reviewed bit-3 NO result for all 36, this establishes rotation up to reversal NO for all 36 cases.

## Profile and geometry

For each homomorphism from the graph-complement group to S5, the profile records the cycle types of the meridian images for the five ordered H-edges (zero, plus-tail, plus-head, minus-tail, minus-head), plus subgroup orders of the tail and head peripheral images. Bit 7 acts on these coordinates by `(z,a,b,c,d,t,h) -> (z,d,c,b,a,h,t)`. The enumeration fixes the first free generator to each of the seven S5 conjugacy-class representatives, enumerates the other generators, and weights by class size. The resulting counts are homomorphism counts, not conjugacy-orbit counts. Every complete profile was independently checked against the actual target presentation and a second generator normalization.

The obstruction argument uses the standard planar H-curve/rail model with marked infinity and four labeled rail branches, as detailed in [the compactified H-graph assessment](../resolution_37/structure/compactified_H_graph_assessment.md) and [H-graph invariant note](../resolution_37/structure/H_GRAPH_INVARIANT.md). Planar knotoid equivalence induces a label-preserving isotopy of this spatial graph. Precomposition with the induced group isomorphism bijects the homomorphisms and preserves their prescribed meridian classes and peripheral subgroup orders. The profile is therefore an invariant; equality is not asserted to imply equivalence. The final audit independently checked the prescribed route crossings and auxiliary insertions on all 72 source and target embeddings.

## Audit trail

- [Structured per-case results and exact bindings](results.json) and [final root verification](root_final_verification.json)
- [Complete S5 batch summary](s5/batch_summary.json), [one full-profile mismatch witness per case](s5/mismatch_witnesses.json), and [pinned preflight](s5/preflight.json)
- [Independent source H-graph audit](root_checks/hgraph36_independent_audit.json), [target geometry audit](root_checks/target_geometry_audit.json), and [72-embedding auxiliary crossing audit](root_checks/auxiliary_crossing_event_audit.json)
- [Independent bit-7 target-profile comparison](root_checks/target_profile_transform_audit.json), [root profile and alternate-normalization verification](root_checks/root_profile_verification.json), and [generator-elimination replay](root_checks/root_elimination_verification.json)
- [Exterior transport report](exterior/RESULTS_36.md) and [transport records](exterior/transport_results_36.json)
- [S3/S4 positive-control regressions](s5/regression_outputs/regression_summary.json) and [H-group method/results note](../resolution_37/structure/H_GROUP_RESULTS.md)

The S5 screen took 29.64 seconds across 36 cases. Maximum observed process RSS was 2,424,832 bytes; no OS memory cap was applied. Each case enumerated 12,096,000 normalized assignments with a 120-second per-case bound (600 seconds total). The final root record confirms manuscript and catalogue hashes are unchanged.
