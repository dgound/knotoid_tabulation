# Extra-verifier source provenance

`source_snapshot/original/manifest.json` gives SHA-256 and byte size for six preserved upstream/original inputs used to prepare this portable bundle: the audited theta-region constructor, orthogonal-layout model/optimizer, original homotopy-index helper, original exact-ray extended-H checker, and independent q15 CSP checker.

Portable execution uses only `vendor/` plus the packaged data and catalogue snapshots:

- `vendor/theta_groups.py` is a byte-identical copy of the archived theta-region geometry source.
- `vendor/model.py` and `vendor/layout.py` are byte-identical copies of the archived diagram model and orthogonal MILP layout implementation. The layout code uses NumPy and SciPy `milp`; no search or workspace path is embedded.
- `vendor/homotopy_index.py` is the original checker helper with only its theta import changed to the colocated `theta_groups.py`.
- `vendor/nonabelian_checker.py` is adapted from the original ray checker: it retains the exact Fraction intersection and normalized extended-H calculations, limits its scope to the four obstruction diagrams, removes unrelated controls/move-fixture work, and writes only the package-local fresh result file.
- `vendor/finite_q15_verification.py` is adapted from the independent q15 GAC/MRV solver: it points to package-local profile, geometry, and output files and removes references to unbundled input paths; its crossing/region CSP, exhaustive search and solution rechecks are unchanged.

The adaptation inputs are preserved byte-for-byte under `source_snapshot/original/`. Result and data files in `data/` preserve the reviewed source witnesses; fresh computed outcomes are rewritten by `verify_extras.py` on each run. The external Arrow check requires Knoto-ID 1.4.0 and its content hash is recorded by the parent screen-NO verification report.
