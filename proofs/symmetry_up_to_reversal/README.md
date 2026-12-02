# Symmetry calculations up to reversal

This package verifies the symmetry columns for 1,137 planar and 156 spherical catalogue entries. It includes the earlier symmetry evidence, the 59-move positive certificate for `5_99`, and the 36 H-curve exclusions. The final totals `(rotatable*, mirror*, strongly achiral)` are planar `(220, 5, 1)` and spherical `(13, 3, 2)`; starred counts exclude the strongly achiral cases.

## Complete verification

Install the dependencies described in [DEPENDENCIES.md](DEPENDENCIES.md), then run from this directory:

```sh
python3 verify.py --knotoid-binary /path/to/polynomial_invariant
```

The executable can instead be supplied through `KNOTOID_POLYNOMIAL_INVARIANT`. The scripts use package-relative paths and can be run from a copy of this directory. They do not need the original research workspace or a search checkpoint.

The complete check:

1. Verifies the earlier positive and negative symmetry evidence and reconstructs the original baseline of 1,293 records. Positive move evidence is replayed; distinguishing invariant values are recomputed. The cited mathematical premises for the knot-type cases remain explicit.
2. Checks the `5_99` move certificate, its exact catalogue binding, and the reverse-rotation fixed diagram at its endpoint.
3. Constructs the H-curve graph from each of the 36 extended Gauss codes and its actual reverse-rotation, preserving the exterior region. It reconstructs the full and reduced presentations and checks all 72 inputs against the archived calculations.
4. Recomputes the finite S5 profiles and verifies the five-meridian cycle-type counts, including the worked `4_80` values 240 and 360 and all eleven grouped rows.
5. Applies the 37 completed cases and checks the final counts and exact ID lists against the preserved table snapshot.

`verification_run.json` records the completed stages. No failed or bounded search is interpreted as a negative result. Equality of invariants is never used to prove equivalence.

To repeat the checks using the saved S5 profiles instead of recompiling and enumerating them, add `--saved-s5`. This still reconstructs the H-curve presentations and checks the earlier evidence.

## Individual entrypoints

- [Earlier evidence](baseline/README.md): `python3 baseline/verify.py`.
- [Knot-type basecases](baseline/positive_basecases/README.md): `python3 baseline/positive_basecases/verify.py`.
- Positive `5_99` certificate: `python3 proofs/5_99/replay_5_99.py`.
- H-curve input construction: `python3 proofs/bit7_s5/construction/rebuild_inputs.py --output-dir /path/to/new/output`.
- Fresh S5 calculation for all 36 source/target pairs: `python3 proofs/bit7_s5/full_recompute/run_full36.py`.
- Saved finite-profile checks: `python3 proofs/bit7_s5/full_recompute/verify_fresh_outputs.py`.
- Final table assembly: `python3 aggregate/build_final_aggregate.py`.

The table assembly command alone checks the stored baseline and final overlays; use the complete verification command to replay the supporting evidence. Verification recomputes the decisive calculations, not every redundant parameter from the original exploratory screens or the searches that discovered the certificates.

## Contents and provenance

`baseline/` contains the earlier evidence, producer source snapshots and portable verification entrypoints. `inputs/` preserves the original aggregate and catalogue snapshots. Historical absolute paths in immutable records identify their original locations; they are not runtime dependencies of the portable checks.

`proofs/bit7_s5/construction/` contains the graph construction and independent presentation audits. The full finite inputs, profile references and counter source are under `proofs/bit7_s5/`. The standalone note and its detailed calculations are in [proofs/hcurve_note/standalone_note_20261202/](proofs/hcurve_note/standalone_note_20261202/README.md).

`aggregate/` contains the final records, CSV counts, exact ID lists, TeX row fragments and source hashes. `proofs/5_99/` contains the positive certificate, its independent Python replay and an optional Rust verifier source snapshot. The Python replay needs no compiler; the optional Rust route can be built with the included Cargo manifest.

The authoritative catalogues and classification labels are not modified by these checks. Large discovery checkpoints, compiled executables and unrelated experiments are excluded.
