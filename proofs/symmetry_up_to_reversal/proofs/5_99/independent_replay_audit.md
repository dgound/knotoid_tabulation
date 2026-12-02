# Independent Python replay audit for planar `5_99`

The saved source-side path connects the catalogue diagram `5_99` to a six-crossing diagram `D` in 59 planar Reidemeister moves. The certificate and manifest are included here. The reverse-direction replay trace starts at `D` and replays the same moves backwards to the exact five-crossing catalogue code.

The trace was checked by the independent Python planar rotation-system verifier. It reconstructs every R1/R2/R3 move from the local face structure and verifies exterior-face transport. The recorded outcome is 1 verified, 0 failed, and 0 inconclusive steps. Reversibility of the moves carries the verified path back to the saved forward direction.

The endpoint `D` is exactly fixed by bit 7 (reversal followed by rotation), including its signed visits and exterior arcs `{2, 6, 10}`. Thus if `K` is the catalogue `5_99` diagram, `K ~ D = bit7(D) ~ bit7(K)`. The package runner checks the source code, transformed target, fixed endpoint, trace endpoints, input hashes, and final aggregate row.

## Reproduce

From this directory, using Python 3.10 or newer:

```sh
python3 -B replay_5_99.py
```

The small verifier dependencies are vendored under `localvendor/`; the command needs no Rust compiler, native extension, or network access. It writes `independent_replay_verification.json` and `replay_package_check.json`.

The separate Rust verifier source is retained under `verifier_source/` for optional cross-checks. The default replay uses the independent Python implementation.

## Provenance

`independent_replay_audit.json` records the SHA-256 hashes of the original certificate, provenance, replay trace, verifier, rotation-system model, and involution helper. The package runner verifies each hash before replay. The original source locations are recorded in that JSON; all required runtime files are included alongside this note.
