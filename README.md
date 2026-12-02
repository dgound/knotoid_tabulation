# Knotoid tabulation and bounded classification

This repository contains the Rust knotoid diagram generator and bounded
classification tools. The generator emits planar extended Gauss-code rows;
the classifier searches for smaller representatives and separates some
candidate pairs. A stopped or exhausted bounded search does not prove
equivalence, inequivalence, mathematical primeness, or a complete
classification.

## Build and generate diagrams

Install Rust with Cargo, then run from the repository root:

```sh
cargo build --release --locked
target/release/knotoid_gen 5 plane > candidates.gc3.tsv
```

The generator argument `N` emits the cumulative crossing levels 1 through
`N`; it omits the zero-crossing diagram. `plane` emits visits, crossing signs,
and one row for each exterior-region arc set. `sphere` (or `signs`) emits visits
and signs without planar exterior data. `arr` emits the realizable signed
over/under visit words without crossing-sign assignments. Add `unique` to retain only the lexicographically selected
orientation representative before exterior-region fan-out; this only filters
orientation reversal and does not quotient all eight permitted
transformations. Generation is exhaustive for its implemented constraints,
and output volume grows quickly with `N`.

The generator writes raw three-column rows in `plane` mode. Classification needs a partition
column containing precomputed invariant values or partition labels and a
status column. This crate does not calculate the loop-arrow polynomial or DBC
Jones invariant; prepare those fields separately. The classifier trusts the
supplied partition values, so matching values are candidate grouping data and
do not prove equivalence.

## Classify candidates

See [CLASSIFICATION.md](CLASSIFICATION.md) for the complete options, checkpoint
format, sidecars, and report details. The main commands are `classify` for
bounded random search and `classifydet` for bounded deterministic search.
Both use one component classifier and accept the same row format.

The public report labels are `prime`, `candidate_prime`, `not_prime`, and
`composite`. A reduction-selected-away row is `not_prime` in the operational
representative sense; that label does not assert the diagram is composite.
The legacy diagram screen can flag a possible split, but only an exact planar
split with two nontrivial factor records from `--factor-invariants FILE` is
reported as `composite`. Without a certificate the class remains searchable
and cannot be promoted to `prime` from that screen alone. Bounded-search
exhaustion does not certify primeness. To report `prime`, supply and document complete
candidate inventory coverage with `--complete-through N`, and ensure all
other classification conditions described in `CLASSIFICATION.md` hold.

By default the search includes identity, mirror, reversal, and their
composition. `--involution` includes all eight permitted transformations.
Polynomial equality never connects rows: components are joined only by exact
diagram matches under the selected transformations or saved connections.

## Tests

Run `cargo test --locked`. The affine regression fixture can be regenerated
with `python3 tests/fixtures/build_affine_fixture.py`; its independent
standard-library solver and published input records are in
`tests/reference/affine_reference.py`.

## Reproducible proof checks

The portable proof packages and their verification record are in
[`proofs/planar_up_to_five/README.md`](proofs/planar_up_to_five/README.md) and
[`proofs/planar_up_to_five/VALIDATION.md`](proofs/planar_up_to_five/VALIDATION.md).

Run the complete suite with:

```sh
sh proofs/planar_up_to_five/run.sh all /absolute/new-output-directory
```

The bounded suite has passed all 23 stages, including the four planar
five-crossing pair checks and reconciliation of the 1,137-entry planar
catalogue through five crossings. Catalogue entries are not necessarily
distinct isotopy classes. Each stage has a hard 256 MiB address-space limit;
see the package validation record for the observed counts and the proof notes
for claim boundaries. These finite computations are not machine-checked formal
proofs.

The symmetry-table calculations are in [`proofs/symmetry_up_to_reversal/README.md`](proofs/symmetry_up_to_reversal/README.md). The package checks the earlier symmetry evidence, replays the move certificates, reconstructs the H-curve presentations and recomputes the finite permutation counts.

Run the symmetry checks with Python, NumPy/SciPy and Knoto-ID 1.4.0:

```sh
python3 proofs/symmetry_up_to_reversal/verify.py --knotoid-binary /path/to/polynomial_invariant
```

## Provenance and licensing

The code was copied from the `rust/` crate in
`dgound/knotoid_classification_code` at source commit
`c1c870c57ecd3be4d52d019fadd886796e5c1d56`. The unrelated `src/bin/zd.rs`,
build artifacts, research outputs, corpora, and checkpoints were excluded.
The original crate had no license file or per-file license headers; this
repository does not add a license grant. The generator's source comments
describe its approach as replacing the permutation-and-filter approach used
by Knoto-ID; this note records provenance and does not make a licensing claim.

The affine proof note in `docs/` cites the public sources it invokes and
identifies which planar-knotoid extension is supplied in the note itself.

## Catalogue dashboard

The static dashboard in [site/](site/README.md) displays planar and spherical diagrams with their classification invariants. It includes 1,137 planar entries through five crossings and 156 spherical entries through six crossings, with the original catalogue statuses and diagram colors preserved. A second page, `site/overview.html`, summarises the same data: counts, crossing profiles, writhe, and diagrams whose stored invariant strings coincide, shown as candidate groupings only.

Preview with `python3 -m http.server 8000 --directory site`, then open http://localhost:8000. Validate with `python3 tools/validate_catalogue.py` and `python3 -m unittest discover -s tools/tests`. New crossing ranges are added through `site/data/manifest.json`; see the site README for the schema and provenance conventions.

The Pages workflow is manual-only. No deployment is triggered by a push. Confirm the intended public audience and configure GitHub Pages before dispatching it.

## Spherical classification reproduction

The isolated spherical workflow uses a topology-specific classifier mode and byte-pinned spherical factor certificates. See [SPHERICAL_REPRODUCTION.md](SPHERICAL_REPRODUCTION.md) for input generation, run commands, expected crossing counts, and limits.
