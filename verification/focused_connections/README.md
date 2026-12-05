# Focused move certificates

These eight certificates resolve the additional connections encountered while
reproducing the planar classification through five crossings. Each contains
actual extended Gauss codes (including the exterior region), every R move on
two forward traces, and the named involution between their terminal diagrams.
The six exceptional pairs are separate and are not identified by these moves.

Build and replay from the repository root:

```
cargo build --release --locked --bin gauss_connect
python3 tools/verify_focused_connections.py --binary target/release/gauss_connect
```

The verifier checks the pinned input and certificate bytes, then replays every
certificate. All eight were also accepted by the retained pre-optimization
verifier. The JSON manifest records the transformation and number of moves.
Search exhaustion is never used as evidence of inequivalence.

See [VALIDATION.md](VALIDATION.md) for the recorded 2026-12-05 build and replay.
