# Verification record — 2026-12-02

The complete `verify.py` workflow passed from a temporary copy containing only files eligible for commit. Generated build directories, bytecode and ignored intermediate outputs were excluded. A Python audit guard rejected access to the original research directories; the explicitly supplied Knoto-ID executable was the external-program exception.

The run took 69.2 seconds on the validation machine. Python 3.11, NumPy 1.26.4, SciPy 1.11.4 and Knoto-ID 1.4.0 were used. This timing is a recorded observation, not a performance guarantee.

- The earlier baseline matches all 1,293 records, including each operation's status and transformed code. Every decided comparison has checked evidence: 4,811 ordinary invariant obstructions, 60 additional rotation obstructions, four special obstructions, 183 exact code matches, 56 replayed positive certificates and 14 theorem-backed knot-type claims. The 44 undecided individual comparisons are preserved; only 37 combined symmetry properties were undecided before the final cases were applied.
- Both the source and actual reverse-rotation H-curve inputs were reconstructed for all 36 cases: 72 exact archived-input matches. Independent checks cover the exterior region, crossing and vertex relations, generator elimination and reconstruction. Twelve additional target presentations reproduce the alternate elimination order needed for rank-four enumeration.
- All 72 fresh S5 enumerations completed. The 36 source profiles match their references; the 36 target profiles match both the transformed source profiles and the saved target references. All 36 five-meridian cycle-type comparisons differ. The worked counts are 240 and 360; the remaining 35 cases match all eleven grouped rows.
- The independent Python replay verifies the 59-move `5_99` certificate and its reverse-rotation fixed endpoint.
- The final table has no undecided symmetry properties. Its bytes are unchanged from the previously reviewed table: SHA-256 `50f19304acde450a34fe9a2d0c63630eda412798fc2067ed36790b666ede9244` for `aggregate/final_per_diagram.jsonl`.

The run reports and all 72 finite profiles are included. `--saved-s5` can check these saved results without compiling the C++ counter. The mathematical premises used for knot-type symmetry and invariant obstructions are stated in the corresponding notes; numerical agreement is not used to infer isotopy or classical knot identification.
