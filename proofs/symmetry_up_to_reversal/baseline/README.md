# Earlier up-to-reversal baseline

This directory reproduces and checks the 1,293-record aggregate as it stood before the 37 planar bit-7 obstruction overlays. The original pre-overlay per-diagram file remains at `../inputs/up_to_reversal_per_diagram.jsonl`; it is treated as a historical comparison target.

## Run the checks

Use Python 3 with NumPy and SciPy available. The Arrow-only and special Jones checks require the Knoto-ID `polynomial_invariant` executable. Set its location explicitly:

```sh
export KNOTOID_POLYNOMIAL_INVARIANT=/path/to/polynomial_invariant
python3 -B baseline/verify.py
```

The tested executable was built from Knoto-ID commit `0c9779d156f8f04689edc33a47b49b4d1758ea24`. Build instructions and third-party requirements are in the Knoto-ID repository. No search checkpoint or compiled executable is bundled.

The top-level `verify.py` in the enclosing package accepts `--knotoid-binary` and forwards it to this check.

## What is checked

The default run checks pinned source hashes, then performs these steps:

1. Replays all 56 saved positive R-move certificates (54 planar paths and 12 spherical moves) with the packaged Python face-rewrite checker. Sphere moves are checked with a fresh temporary infinity face at each move, while retaining the signed Gauss word.
2. Recomputes the 60 reviewed extra rotation obstructions in four families; separately rechecks the other screen-based obstruction witnesses and four exceptional closure/Alexander obstructions.
3. Rechecks the 11 classical knot-type basecase diagrams, endpoint-region hypotheses and 22 closure-polynomial consistency checks. Their positive claims retain the cited classical knot identifications and public theorem premises; polynomial equality alone is not used to identify a knot.
4. Runs the historical oriented-column producer against the included screen-result snapshots, four reviewed extra-negative ledgers, basecase data and saved verified search results. It requires all 1,293 `(space,id,crossings,mirror,rotation)` rows to match the pinned earlier oriented table.
5. Runs the historical aggregate logic with portable local inputs and requires every earlier per-diagram status to match the pinned pre-overlay aggregate. This should report 37 unresolved properties, all planar rotation-up-to-reversal cases.

The exact screen-result snapshots, producer sources and special reviewed records are retained under `inputs/source_snapshot/`; their content hashes are in `inputs/source_snapshot/SHA256SUMS.json`. The old oriented table there is only a comparison target for the producer rebuild. Rebuild scripts use paths relative to this package and write generated files under ignored directories.

## Scope and limits

This is a reproducible reconstruction from the pinned earlier evidence plus fresh decisive-witness and certificate checks. It does **not** rerun every original invariant screen for all 1,293 diagrams, and does not repeat the bounded identity searches. The earlier producer outputs remain historical inputs; the selected obstruction witnesses and saved positive paths are independently replayed. Search exhaustion is never used as a negative result.
