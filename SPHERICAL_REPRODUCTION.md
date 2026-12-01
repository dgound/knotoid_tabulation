# Spherical classifier reproduction

The maintained Rust classifier supports spherical canonicalization and spherical moves. `--sphere` pins topology in checkpoints; `--involution` explicitly selects all eight permitted transformations. Keep spherical inputs, checkpoints, and outputs separate from planar runs.

The current run state is tracked separately in [SPHERICAL_RUN_STATE.md](/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130/SPHERICAL_RUN_STATE.md). It records checkpoint observations, provenance hashes, test totals, and pending work; it does not replace the checkpoint or log.

## Rebuild the candidate input and factor sidecar

From the maintained repository root, set `REPRO` to the prepared workspace directory and use a new output directory:

```sh
REPRO=/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130
python3 tools/build_spherical_inputs.py \
  --targets "$REPRO/prep_full/targets.tsv" \
  --arrows "$REPRO/arrows_full/arrow_polynomials.tsv" \
  --out-dir "$REPRO/prep_rebuilt_20261201"
```

The generator matches target IDs exactly, rejects duplicate IDs and arrow error rows, recomputes normalized keys from each printed direct arrow polynomial with `tools/arrow_polynomial.py`, and writes candidates, candidate IDs, the `arrow_orbit_key` factor sidecar, and a JSON hash manifest. The factor file records the exact source arrow-table SHA-256 and maximum crossing count. Existing output directories containing files are never overwritten.

## Input and classifier run

Spherical candidates have four tab-separated columns:

```text
visits<TAB>crossing-signs<TAB>arrow-orbit-key<TAB>status
```

For the empty diagram, use `empty_diagram` for visits and leave signs empty. Legacy five-column rows with an in-range auxiliary arc list between signs and the arrow key are accepted, but that list is discarded. Endpoint values in spherical Gauss codes are only a deterministic auxiliary tail-region choice and do not participate in spherical equality.

The prepared inventory profile and current run counts are recorded in [SPHERICAL_RUN_STATE.md](/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130/SPHERICAL_RUN_STATE.md). Recorded batches used the native ARM64 binary `run/internal_blocks_knotoid` (SHA-256 `1b24f481fc423ff65305c403096155e13d94a2e20ff1d4f6ee26af91baaa1057`). To build from the maintained repository root, use its normal release target:

```sh
cargo build --release --bin knotoid --offline --locked
KNOTOID="$PWD/target/release/knotoid"
REPRO=/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130
cp "$REPRO/run/batches/round_0700/state.checkpoint" "$REPRO/run/reproduction.checkpoint"
arch -arm64 env RAYON_NUM_THREADS=8 "$KNOTOID" classify \
  "$REPRO/prep_full/candidates.tsv" 1000 10 20261130 \
  --sphere --involution --resume --max-rounds 1000 --stall-rounds 0 --complete-through 6 \
  --sphere-factor-invariants "$REPRO/prep_full/spherical_factor_invariants.tsv" \
  --checkpoint "$REPRO/run/reproduction.checkpoint" \
  --output "$REPRO/run/reproduction.tsv"
```

Use `--resume` when the selected checkpoint already contains saved state. For a fresh run, select a new checkpoint and output path and omit `--resume`. Archived checkpoints are stable inputs; do not copy or reuse the active checkpoint while its process is running. To attach the sphere factor sidecar to an earlier spherical checkpoint, preserve the pre-attachment checkpoint and resume with the same classifier arguments plus `--resume --attach-sphere-factors`. The factor sidecar bytes are pinned; a byte change or topology change requires a fresh checkpoint. Missing factor keys and unsuccessful splits remain inconclusive. Positive spherical composite certificates cover exact closed prefix splits and verified internal-block factors, each with indexed, nontrivial arrow-orbit keys. These certificates can establish composite status; failure to find one never establishes primeness, and uncertified cases remain candidates. Planar sidecars, planar rules, and positive affine bounds are not used.

## Compare against the named catalogue

Compare the final consolidation report with the 156 named spherical representatives:

```sh
REPRO=/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130
python3 tools/compare_spherical_catalogue.py \
  "$REPRO/run/classification.tsv.consolidation.tsv" \
  "$REPRO/prep_full/targets.tsv" \
  site/data/spherical-through-6.json \
  --output "$REPRO/run/comparison.json"
```

The comparator matches signed Gauss words under the eight allowed spherical transformations and ignores arrow-polynomial values. It fails closed if a reference maps to a composite or trivial component, or if class identifiers, reference names, or reference spherical orbits are duplicated. A complete-catalogue check requires all named references to map and every nonempty noncomposite component to contain exactly one named reference. It does not import reference `prime` statuses, treat invariant equality as equivalence, or prove isotopy for computationally connected rows. Reference representatives and current comparison counts are documented in the run-state file.

## Audit saved-search targets

To recompute Arrow orbit keys for source codes and saved targets in a checkpoint, choose a new audit output directory and pass the exact original candidate TSV plus a Knoto-ID 1.4.0 executable:

```sh
REPRO=/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130
python3 tools/audit_spherical_checkpoint.py \
  "$REPRO/run/state.checkpoint" "$REPRO/prep_full/candidates.tsv" \
  "$REPRO/move_audit/audit_round_100_new" \
  --engine /absolute/path/to/knoto-ID-1.4.0 --workers 8
```

The auditor verifies the checkpoint topology, input bytes, and row partitions; it copies and hashes the checkpoint before writing audit batches. It does not mutate the live checkpoint or classifier log. Equal Arrow keys are candidate groupings, not equivalence proofs.


## Focused spherical connection evidence

The standalone spherical search, Rust certificate replay, independent Arrow audit, and guarded checkpoint importer are documented in [FOCUSED_SEARCH.md](FOCUSED_SEARCH.md). Only replayed positive certificates can be imported. Bounded exhaustion remains unresolved, and invariant equality is not treated as diagram equivalence. Focused search is not automatically integrated into the main classifier.

## Completed spherical classification

The round-3,876 spherical run completed the named-catalogue check with 31 replay-verified connections. Its portable, source-based certificates and replay instructions are in [the verification bundle](verification/spherical_reproduction/README.md). The authoritative checkpoint retains candidate labels; published-reference primeness is recorded separately in the reproduction archive.
