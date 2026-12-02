# Extra oriented-rotation obstructions (60 rows)

`verify_extras.py` independently replays four reviewed evidence families used for the oriented rotation NO column: 46 planar homotopy-index obstructions, eight short-height obstructions, four nonabelian extended-homotopy obstructions, and two finite-quandle coloring obstructions. The output is one JSON object on stdout; success has `status: "passed"`, `rows: 60`, and family counts. Any mismatch exits nonzero.

The checker uses only paths relative to this package. Python must provide NumPy and SciPy's `scipy.optimize.milp` for fresh orthogonal layouts in the four-ray family; tested with Python 3.11, NumPy 1.26, SciPy 1.11. The finite-color checker uses Python's standard library. No diagram-equivalence search is performed; the finite-color checker exhaustively enumerates the finite CSP.

The height-family check additionally needs the maintained Knoto-ID 1.4.0 `polynomial_invariant` executable, specified as `--knotoid-binary PATH` or by `KNOTOID_POLYNOMIAL_INVARIANT`. The executable (version 1.4.0; maintained source at `https://github.com/dgound/Knoto-ID`, commit `0c9779d156f8f04689edc33a47b49b4d1758ea24`) recomputes the spherical arrow polynomial from each signed Gauss code; the checker verifies a nonzero `L_i` term and independently computes dual-graph tail-to-head distance 2. By Gügümcü–Kauffman, Corollary 5.1, such a term certifies properness; Linov, *Signed Heights of Knotoids*, Corollary 6.8, says no proper knotoid of height below 4 is rotatable. Planar rows follow by the equivariant forgetful map to the sphere.

Run from this directory or any working directory:

```sh
KNOTOID_POLYNOMIAL_INVARIANT=/path/to/polynomial_invariant python3 verify_extras.py
```

For the nonabelian family, `verify_extras.py` launches `vendor/nonabelian_checker.py`, which lays out each catalogue diagram with the vendored audited MILP geometry model, checks 9–10 generic rational rays per diagram using exact rational intersection arithmetic, cross-checks abelianization against the independent face-potential H calculation, and compares the normalized extended H with the rotation relation in Nikonov, *Homotopy index polynomials for knotoids*, Proposition 7. The fresh run must make ordinary H rotation-equal but extended H rotation-unequal on each case.

For the finite family, `verify_extras.py` launches `vendor/finite_q15_verification.py`. This independently builds the S5 double-transposition quandle and automorphism, constructs the crossing/region CSP from vendored `theta_groups.py`, counts all solutions by generalized arc consistency and MRV, and rechecks each coloring against every equation. It confirms the fixed-boundary profile counts for both original and rotated codes; unequal counts obstruct equivalence.

The homotopy family is recomputed by `vendor/homotopy_index.py` for source and rotation codes, and both results are checked against the record and exact catalogue row. The archived diagnosis records in `data/` are kept as provenance; they do not supply the fresh computed outcomes above.
