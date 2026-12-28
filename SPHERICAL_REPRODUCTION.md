# Spherical classification reproduction

For a fresh spherical run, follow [Fresh classification
reproduction](REPRODUCTION.md) with `--space spherical`. This path starts with
the Rust generator's raw signed Gauss rows, evaluates the spherical arrow
polynomial for every generated row using the pinned Knoto-ID engine, runs the
Rust sphere preparation and exact move reductions, maps the freshly evaluated
normalized invariants through the generated source map to the matching
prepared target IDs, then builds the spherical factor sidecar and classifier
input. A missing, failed, misaligned, or inconsistent invariant evaluation
stops the pipeline before classification.

The driver uses the spherical topology mode and all eight permitted
involutions. It disables affine bounds and classifier rules for this
reproduction. `--unique` can reduce generator output by reversal only; it
does not quotient all eight transformations. Use a new output directory and
retain the raw rows, evaluated table and metadata, prepared targets and source
map, factor sidecar, classifier checkpoint and report, logs, and run manifest.
The manifest and evaluator metadata record generated-input hashes, engine
binary hashes, output hashes, and the commands used.

The default search budget is finite. Raising the maximum rounds when resuming
from the same checkpoint extends that cumulative budget; it does not turn
search exhaustion into proof. Matching arrow keys only group candidates, and
unsuccessful searches remain inconclusive. The workflow does not import
catalogue labels or optimize itself around unresolved pairs.

## Spherical row and resume conventions

The classifier input has four tab-separated fields:

```text
visits<TAB>crossing-signs<TAB>arrow-orbit-key<TAB>status
```

The prepared target inventory also retains `aux_tail_arcs` for deterministic
planar parsing. Those auxiliary endpoints do not participate in spherical
canonicalization or equality. The generated `sphere-factor-invariants.tsv`
contains the normalized Arrow key for each prepared target and records the
evaluated table hash and crossing bound. Keep its exact bytes unchanged when
resuming; a changed sidecar, topology, inventory, or classifier settings
requires a fresh checkpoint. Missing factor keys and unsuccessful factor
splits remain inconclusive. The driver uses `--sphere`, `--involution` and
`--sphere-factor-invariants`. Add `--resume` only when resuming an existing
checkpoint.

To compare a completed run with the named spherical catalogue, substitute the
path to its output directory for `RUN`:

```sh
python3 tools/compare_spherical_catalogue.py \
  RUN/classified.tsv.consolidation.tsv \
  RUN/prepared/targets.tsv \
  site/data/spherical-through-6.json \
  --output RUN/comparison.json
```

The comparison matches signed Gauss words under the eight allowed spherical
transformations and ignores Arrow-polynomial values. It does not import
catalogue status labels or treat invariant equality as equivalence. A bounded
search or a catalogue match is computational evidence with the claim limits
described in [CLASSIFICATION.md](CLASSIFICATION.md).

For the independent move verifier, focused-connection evidence, and bundled
certificate replay, see [the portable spherical verification
bundle](verification/spherical_reproduction/README.md) and
[focused-search documentation](FOCUSED_SEARCH.md). The fresh workflow does
not depend on workstation-local checkpoints, tables, or run-state files.

## Replaying the spherical connections

The [Zenodo verification package](https://doi.org/10.5281/zenodo.25616435) contains the full
spherical replay. The smaller bundle in this repository covers 31 focused
connections and two alternative paths. Its `SOURCE_SHA256SUMS` records the
original Rust revision. To check those hashes without changing your working
tree, run the following commands from the repository root.

```sh
bundle="$PWD/verification/spherical_reproduction"
(cd "$bundle" && shasum -a 256 -c SHA256SUMS && shasum -a 256 -c BUNDLE_MANIFEST_SHA256)
original=$(mktemp -d)
git archive b591af0d2f7eb24e6f5da8b204cec6bd7c8f29fb Cargo.toml Cargo.lock src | tar -x -C "$original"
(cd "$original" && shasum -a 256 -c "$bundle/SOURCE_SHA256SUMS")
```

The current verifier can replay the same certificates. Set `BUNDLE` to the
absolute bundle path and follow [Replay the proofs](verification/spherical_reproduction/README.md#replay-the-proofs)
after building it.

```sh
cargo build --release --locked --bin gauss_connect
BUNDLE="$bundle"
VERIFIER="$PWD/target/release/gauss_connect"
```

## Check the spherical moves independently

The following test emits small spherical diagrams and all the move edges
examined by the test. The Python script evaluates the oriented arrow
polynomial at both ends of each edge. Supply the Knoto-ID executable with
`--engine` or put `polynomial_invariant` on your PATH.

```sh
cargo test --locked --test spherical_moves emit_small_sphere_move_audit -- --ignored --nocapture > moves.tsv
python3 tools/verify_spherical_moves.py moves.tsv audit --engine /path/to/polynomial_invariant
```
