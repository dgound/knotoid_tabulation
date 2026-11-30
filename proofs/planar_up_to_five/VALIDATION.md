# Validation record

The complete portable verification suite passed on 2026-11-29 (local date).
All 23 stages passed on Linux under the declared hard caps: 256 MiB address
space, 120 seconds CPU, and 120 seconds wall time per stage.

The four-pair package verified the four planar five-crossing comparisons. Its
fresh report gives the theta representation class counts, in original/reverse
order, as 0/1, 2/3, 1/0, and 1/3 for `5_7/5_421`, `5_19/5_796`,
`5_21/5_814`, and `5_24/5_891`, respectively, alongside the prescribed affine
color counts for all eight images.

The primeness reconciliation covered all 1,137 named planar catalogue entries
through five crossings. Its verified route counts were 278 sphere-trivial,
506 baseline DBC-nondivisibility, 20 baseline spherical-prime seeds, 71
baseline connected-prime references, followed by additional stages of 142,
41, 55, and 24 entries. These are catalogue entries, not a claim of 1,137
distinct isotopy classes.

The DBC divisibility replay uses supplied, hash-pinned DBC records as inputs;
it does not recompute every DBC polynomial from raw diagrams. See the package
README and proof notes for the scope and mathematical claim boundaries. The
validation run summary and generated reports are not bundled with the package;
rerun the command in the package README to produce fresh output.
