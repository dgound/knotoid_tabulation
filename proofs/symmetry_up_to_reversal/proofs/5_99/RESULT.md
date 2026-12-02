# Planar `5_99`: confirmed rotatable up to reversal

The original planar `5_99` diagram is rotatable up to reversal under the strict oriented planar Reidemeister convention. Here `revrot` means reversal composed with rotation. A saved source-side checkpoint contains the six-crossing diagram

```text
-1,-2,-3,4,-5,-6,2,5,-4,3,6,1|--+++-|2,6,10
```

It is exactly fixed by `revrot`, including its exterior arcs, and the saved 59-move path from the original `5_99` code to this diagram passed the pinned strict-oriented verifier. The same 59 moves, reversed, also passed the independent Python face verifier (1 verified, 0 failed, 0 inconclusive). Applying `revrot` to that path gives the connection from `revrot(K)` to the same fixed diagram `D`; hence `K ~ D = revrot(D) ~ revrot(K)`.

This establishes the label's content under the up-to-reversal convention. The historical writer that produced the old label was not identified, so this does not establish how that historical result was generated. No move search was expanded, and no manuscript or frozen summary was changed.

## Replay

From the project workspace root, run:

```sh
symmetry_recomputation_20261201/search/target/aarch64-apple-darwin/release/gauss_connect --verify --oriented symmetry_recomputation_20261201/up_to_reversal/original_5_99_audit/checkpoint_states/fixed_point_depth59_manifest.tsv saved_fixed_point_depth59_candidate symmetry_recomputation_20261201/up_to_reversal/original_5_99_audit/checkpoint_states/fixed_point_depth59_certificate.tsv
```

The verifier reports `verified-oriented-v1 saved_fixed_point_depth59_candidate identity 59`.

## Audit records

- [Saved path certificate](checkpoint_states/fixed_point_depth59_certificate.tsv)
- [Certificate manifest](checkpoint_states/fixed_point_depth59_manifest.tsv)
- [Checkpoint provenance and parent chain](checkpoint_states/fixed_point_depth59_provenance.json)
- [Independent root verification](root_symmetry_verification.json)
- [Saved fixed-point inventory](checkpoint_states/fixed_point_candidates.json)
- [Independent Python reverse replay and reproducible command](checkpoint_states/independent_replay_audit.md)
- [Independent Python verification report](checkpoint_states/fixed_point_depth59_independent_verification.json)
