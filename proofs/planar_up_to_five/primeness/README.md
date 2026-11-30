# Planar primeness reproducibility package

The full bounded run passed all 12 primeness stages and reconciled all 1,137 named planar catalogue entries through five crossings under the admissible planar head-tail product convention stated in the included proof notes. Its proof-level partition is 278 sphere-trivial entries, 41 normal or reverse-normal entries with independently established spherical primeness, and 818 DBC-nondivisibility entries. Within those groups, the 41 split as 20+7+2+7+5 reference cases; the 818 split as 782 spherical-prime-image cases and 36 spherical-composite-image cases. These are catalogue entries, not necessarily distinct isotopy classes. The result does not assert that every composite type has a displayed factorization within the same crossing bound.

## Run

Use the shared bounded proof runner from the parent proof directory. It reads stages.json, starts a fresh temporary working copy, clears each stage's declared outputs before execution, and runs each stage in Linux with hard RLIMIT_AS and CPU limits of 256 MiB and 120 seconds. Stages run in order and stop at the first failure. The fixture preparation stage streams and hash-checks every archive member before any verifier runs.

All paths in the scripts and stage list are package-relative. data/ contains the compressed, pinned finite input archive and per-member hashes. vendor/tools/ contains only the source modules imported by the replay scripts. scripts/audit/ preserves the original audit directory structure needed by those scripts. provenance.json records original and staged source hashes.

## Evidence stages

The stages replay the 16 saved closure reductions, rebuild the four endpoint-closed knot certificates, and bind all 20 spherical-prime seeds to exact catalogue and generator codes. The seed check recomputes planarity, endpoint placement, shortest shortcut paths, closed projection alternation, and the cut test for each four-knot diagram. It checks the saved planar invariant strings against the crossing-free values; those invariant values are pinned inputs and are not recomputed from the Gauss codes here.

The bounded baseline verifier replays forest paths supporting the 278 sphere-trivial cases, 506 DBC-nondivisibility cases, and 712 candidate-to-endpoint connections. It binds all 41 exact endpoint catalogue references; 31 occur among those 712 normal-component matches. The 143 selected spherical connections are independently replayed, including the endpoint references used by later transfers. Four additional proof stages replay the 142, 41, 55, and 24 later certificates. The final reconciliation requires a disjoint, exact union of these result sets with the pinned catalogue.

The DBC divisibility replay performs exact Laurent-polynomial arithmetic on the supplied DBC records. It does not recompute every DBC polynomial from the raw diagram. The package preserves the invariant records and their provenance so that this input boundary is explicit.

## Outputs and claim boundary

verified_coverage.json records the category counts, the exact 1,137 catalogue names, a per-entry certificate route, and hashes for the pinned catalogue, archive, and fresh stage outputs. Some retained proof notes describe earlier intermediate counts; the final current coverage is the fresh verified_coverage.json result. The proof notes under scripts/audit/ state the cited mathematical results and the admissible product convention. No negative conclusion is drawn from disconnected bounded-graph components, and the package does not promote historical catalogue labels to premises.
