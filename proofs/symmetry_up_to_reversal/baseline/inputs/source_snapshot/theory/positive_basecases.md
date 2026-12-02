# Positive knot-type symmetry basecases

The machine-readable row-level audit is in [positive_basecases.json](positive_basecases.json). It covers the exact catalogue representatives `3_1`, `4_1`, `5_1`, `5_2` in the plane and those four plus `6_1`, `6_2`, `6_3` on the sphere.

## Conclusions

- **Sphere rotation:** all seven listed records are knot-type, so they are rotatable by Barbensi–Buck–Harrington–Lackenby, Remark 2.5. Their raw signed Gauss words and signs match the named source-table rows exactly.
- **Plane rotation:** the four listed planar records have their tail and head in the same computed face, and that face's arc-index set is exactly the row's designated exterior-arc set. They are therefore normal representatives of knot-type knotoids. Turaev's normal-diagram map is equivariant under the involutions, hence rotation as their composition, so the same rotation conclusion applies to these four exact planar representatives.
- **Mirror equality:** no exact cyclic signed-code match was found for the `mir` transform of these rows; all three checks are inconclusive. For `4_1` in plane and sphere, however, the code has an exact match to the `sym` transform (crossing signs negated, visits retained) at shifts 2 and 6. Since these rows are knot-type and Barbensi's Remark 2.5 says symmetry and mirror coincide for knot-type knotoids, this gives mirror equality for those representatives. For `6_3` on the sphere, KnotInfo's fully-amphicheiral entry supplies the oriented mirror equality. In KnotInfo's oriented-pair convention, fully amphicheiral includes equality with the oriented mirror, not merely unoriented achirality.

## What was checked from the files

For each row, the web dataset and the historical named source table agree exactly on `(Gauss visits, crossing signs, exterior arc indices)`. A rotation-system face reconstruction gives one common face for the tail and head. For planar rows, the arc-index set of this face equals the designated exterior list; for spherical rows it agrees with the source table's auxiliary displayed-region list. The latter is only a face locator, not a choice of an exterior structure on the sphere.

The ordered over- and under-closure normalized bracket polynomials were independently recomputed from each exact signed Gauss word using the vendored `signed_height.py` helper. All 22 results (two closures for each of 11 rows) agree coefficient-for-coefficient with the data strings. This is a consistency check; equality of brackets is **not** used as a knot-isotopy argument.

The standard knot names are inherited from the named classical-knot rows of the supplied plane and sphere tables, with an exact Gauss-code cross-check into the web records. The audit does not infer `3_1`, `4_1`, etc. from the closure polynomial. It also does not construct a new Reidemeister sequence from each closure to a Rolfsen diagram; that named-diagram identification remains sourced to the catalogue.

For the direct checks, the chosen crossing-free closure produces a cyclic word. The repository's `mir` transform negates both visits and crossing signs; `sym` negates crossing signs while retaining visits. We tested all cyclic basepoint shifts and first-appearance relabelings for both. No `mir` code match was found. Exact `sym` code matches occur for `4_1` (plane and sphere), which is then converted to a mirror result only using the cited knot-type theorem. No exact code match was found for `6_3`; its mirror conclusion uses KnotInfo. The reversal check (reverse cyclic traversal, preserve old-label crossing signs) also found no exact code matches. A nonmatch is inconclusive because a knot isotopy may require Reidemeister moves. Full details and hashes are in [closed_gauss_mirror_checks.json](closed_gauss_mirror_checks.json), reproducible with [check_closed_gauss_mirror_codes.py](check_closed_gauss_mirror_codes.py).

## Public sources

- Barbensi et al., *Knotoids*, Definition 2.4 and Remark 2.5: [paper PDF](https://people.maths.ox.ac.uk/lackenby/knotoidsARXIVE.pdf#page=6).
- Turaev, *Knotoids*, Osaka J. Math. 49 (2012), §10: the normal-diagram map and its equivariance under reversion, symmetry, and mirror: [paper PDF](https://ir.library.osaka-u.ac.jp/repo/ouka/all/10080/ojm49_01_195.pdf#page=29).
- Sage's KnotInfo reference states the oriented symmetry convention (`K=K^m` for positive amphicheirality; fully amphicheiral means all three symmetries) and lists `K6_3` as fully amphicheiral: [KnotInfo symmetry type](https://doc.sagemath.org/html/en/reference/knots/sage/knots/knotinfo.html). Knot Atlas gives the same convention and identifies `4_1` as the first fully amphicheiral knot: [Three Dimensional Invariants](https://katlas.org/wiki/Three_Dimensional_Invariants).
- The table naming convention is the standard Rolfsen crossing-number notation: [Knot Atlas Rolfsen Table](https://katlas.org/wiki/Rolfsen_Table).

The JSON pins SHA-256 hashes for both datasets, both source tables, and the helper used for the computations. No manuscript, repository, or source catalogue was modified.
