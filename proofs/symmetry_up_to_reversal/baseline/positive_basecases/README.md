# Knot-type symmetry basecases

Run `python3 baseline/positive_basecases/verify.py` from the package root. Only Python's standard library is required.

The check binds eleven exact diagrams to the pinned named catalogues, reconstructs their regions, verifies the common endpoint region (and the designated exterior region for the four planar representatives), and recomputes all 22 ordered closure polynomials. It also repeats the three original oriented cyclic Gauss-code comparisons and preserves their inconclusive outcomes. The original calculation, public references, source files and hashes are included in `sources/` and `provenance.json`.

The fourteen positive symmetry conclusions use the stated public knot-type rotation results, the normal-representative correspondence for the planar cases, and the known amphicheirality of the named classical knots for the three mirror claims. The computation checks the hypotheses and exact source binding. Closure-polynomial equality is only a consistency check; it does not recognize a knot. The classical-name identification remains an explicit premise inherited from the named source catalogue, as in the original proof material.

`verification.json` records the fresh checks and the mathematical premises separately. No bounded search failure is used as a negative result.
