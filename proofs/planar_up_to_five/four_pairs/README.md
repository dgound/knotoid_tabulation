# Four planar knotoid pair proofs: reproducibility package

This package collects the finite affine-coloring checks and the unified
theta-group checks for the four pairs
`5_7/5_421`, `5_19/5_796`, `5_21/5_814`, and `5_24/5_891`.
All required Python code uses the standard library. Run the ordered entries in
`stages.json` from a clean copy of this directory. A runner should impose its
own per-stage limits; the finite checks are designed to be bounded and do not
require generated caches or installed packages.

`stages.json` includes the published signed-Gauss-code/rotation conversion
check, the affine calculation for all eight involution images, the unified
theta reductions and subgroup certificates, the independent older-pair
audits, and `final_validator.py`. The validator independently marginalizes
the affine solver's five-coordinate tuple counts over the two arc colors and
checks the four prescribed three-region-color table rows and eight images.
It then checks the reported theta class asymmetries and the S5/S6 subgroup
counts. For `5_19/5_796`, the affine prescribed-color row leaves both reverse
and mirror-reverse; the unified S5 theta count is mirror-invariant and supplies
the remaining mirror-reverse exclusion. The other three pairs retain only the
reverse comparison after the affine table, and their reversal is excluded by
the corresponding theta count.

After the final stage passes, the runner writes the fresh
`four_pairs/four_pairs_verified.json` result under the selected output
directory. It records the prescribed colors and base/eight-image counts, the
theta class counts, how theta evidence handles the residual affine matches,
and explicitly limits the verified claim to these four pairs.

## What the checks support

The written appendix gives the coloring invariance argument and the theta
presentation reductions. The scripts verify finite equations, presentations,
permutation assignments, subgroup orders, and consistency of the displayed
tables with archived calculation data. They are executable finite checks, not
proof-assistant formalizations. The two published Moltmaker–van der Veen
separations remain cited public results; they are not re-proved here.

The package does not independently re-establish the complete planar inventory
through five crossings, crossing minimality, or primeness. Matching coloring
or representation counts alone do not prove equivalence. The scope is the
four pairwise planar inequivalence proofs, using the public diagram data and
the cited spherical-knotoid/theta-graph and spatial-graph presentation
results stated in the appendix. Spherical non-reversibility excludes a planar
equivalence because a planar equivalence induces the corresponding spherical
equivalence; no converse is used. Exterior-region data are retained in the
affine calculation and are not inferred from spherical data.

## Sources and provenance

- `tmp/independent_equivalence/AFFINE_COLORING_PROOF.md` records the affine
  calculation conventions and finite table interpretation.
- `tmp/independent_equivalence/affine_orbit_audit.py` is the original affine
  solver. It imports `PUBLISHED` and `rotation_faces` from the included
  `biquandle_certificates/tools/conversion_audit.py`; that module has only
  standard-library imports on the default path. Its optional
  `--check-legacy` mode is intentionally not used because it imports the
  legacy project pipeline.
- `tmp/independent_equivalence/unified_theta_proof/` contains the current
  proof appendix excerpt, theorem excerpt, full crossing-presentation
  verification artifact, and the source-to-theta and finite theta checks.
- `tmp/independent_equivalence/independent_final_audit/` contains the
  independently implemented S5/S6 calculations and source/reduction
  crosschecks for the two pairs established earlier.
- `manuscript_snapshot/proofs_calculations.tex` is the current manuscript
  appendix snapshot, including the appended A6 material. The proof-package
  appendix excerpt above it is the synchronized proof source; the pair-proof
  material agrees with this current snapshot. Neither file is built here.
- `tmp/independent_equivalence/unresolved_pairs.txt` is the exact published
  input table used by the conversion audit.

The adjacent `provenance.json` records each copied source's original path and
SHA-256 beside its staged path and SHA-256. Copied proof code is preserved
byte-for-byte; only `final_validator.py`, this README, `stages.json`, and the
provenance record are package additions. The source manuscript also contains
other material; only the appendix snapshot needed for this proof scope is
included.
