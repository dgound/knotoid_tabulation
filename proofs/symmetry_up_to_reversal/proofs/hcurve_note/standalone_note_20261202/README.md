# Standalone H-curve symmetry note

The note proves that 36 listed planar knotoid diagrams are not equivalent to their reverse-rotations, using cycle-type counts of representations of the compactified H-curve graph complement group in $S_5$. It gives a worked $4_{80}$ count and disjoint count-difference groups for the other 35 diagrams.

- `standalone_hcurve_symmetry.tex` is the source.
- `standalone_hcurve_symmetry.pdf` is the compiled, four-page note.
- `calculations/` contains the worked-count derivation, grouped tables, count aggregations, and a portable evidence bundle. Full inputs, presentations, reconstructions, profiles, and audits are kept under `calculations/verification/`, outside the prose note.

Compile from this directory with:

```sh
tectonic -X compile standalone_hcurve_symmetry.tex
```

The supplied lightweight checks can be run with:

```sh
python3 calculations/verify_bundle.py
python3 calculations/verify_profiles.py
python3 calculations/verify_4_80_miniature.py
```

The result combining reverse-rotation exclusions with the previously reviewed rotation-only exclusions is recorded in [the bundled results](../../bit7_s5/RESULTS.md) and [root final verification](../../bit7_s5/root_final_verification.json). This note proves the reverse-rotation part; it does not reprove the rotation-only part.

The geometric model cites Moltmaker and van der Veen, [“New Quantum Invariants of Planar Knotoids,” *Communications in Mathematical Physics* 402 (2023), 695–722](https://doi.org/10.1007/s00220-023-04738-1), §2.1, Definition 4 and Proposition 2.

No manuscript or catalogue files were changed.
