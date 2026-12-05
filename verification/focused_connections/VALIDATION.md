# Focused connection certificate validation

Validated on 2026-12-05 at source revision
`138363801cc30ff342afdf1701b41e99366d02cf`.

From the repository root, the portable commands are:

```sh
cargo build --release --locked --bin gauss_connect
python3 tools/verify_focused_connections.py --binary target/release/gauss_connect
```

Both commands succeeded with exit code 0. On the validation machine, the
default Cargo launcher was Intel while the selected Rust target was ARM64. The
build succeeded using the installed native toolchain at
`$HOME/.rustup/toolchains/stable-aarch64-apple-darwin/bin/cargo` and `rustc`
via a process-local `PATH` and `RUSTC` override. The build took 9.52 seconds;
the replay took 0.055 seconds. The verifier confirmed the pinned jobs and
certificate hashes before replaying all eight certificates:

| Certificate | Transformation | Moves |
| --- | --- | ---: |
| `orbit_365_class637_to_388` | `reverse` | 30 |
| `orbit_382_class439_to_405` | `identity` | 199 |
| `orbit_840_class891_to_894` | `reverse` | 197 |
| `orbit_870_class1029_to_923` | `identity` | 117 |
| `orbit_870_class928_to_923` | `reverse` | 132 |
| `orbit_878_class932_to_934` | `reverse` | 187 |
| `orbit_887_class942_to_1096` | `identity` | 186 |
| `orbit_888_class943_to_1102` | `change_sign` | 222 |

All eight replayed successfully, for 1,270 moves total. The release binary's
SHA-256 was
`81955dc3d96f9761eaa1742f571efb8c0e89a08473714c6326142701e3b468af`.
This validation covers these eight certificates only; it makes no connection
claim about the six exceptional pairs.
