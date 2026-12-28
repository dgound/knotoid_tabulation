# Focused connection search

`gauss_connect` searches for an explicit connection between two planar extended
Gauss codes, up to reversal, crossing switch, projection reflection, and their
compositions. Equal invariants are not used as evidence of a connection.
This utility does not change classification labels or the main checkpoint.

Build with `cargo build --release --locked --bin gauss_connect`. A job manifest
has the header `job_id<TAB>source_gc<TAB>target_gc`; each code is
`visits|signs|exterior_arcs`. Visits and exterior arcs accept spaces or commas.
The crossing-free code is `||0`.

```
target/release/gauss_connect jobs.tsv JOB_ID 9 200000 frontier.gcs5 result.tsv
target/release/gauss_connect jobs.tsv JOB_ID 9 500000 frontier.gcs5 result2.tsv --resume
target/release/gauss_connect --verify jobs.tsv JOB_ID result.tsv
```

The search keeps one state per orbit under all eight permitted transformations
on each side. The key uses `compare_gc`, including the designated exterior
region. Stored nodes retain the actual diagrams and R moves, rather than
silently replacing them by symmetry images.

Each side follows one new continuation at a time, preferring reductions and
RIII moves. Crossing additions that immediately allow an RIII move involving a new crossing
receive priority. Other crossing additions remain available. Other choices are deferred;
after at most 64 scheduled expansions, the search revisits its oldest deferred
branch. Both ends take turns. Move ordering is deterministic, including its
diversification of insertion sites. There is no immediate simplification that
automatically removes every new curl, and no unrecorded multi-move shortcut.
Use `--seed U64` to choose a reproducible move ordering; it defaults to zero.
The seed is part of the checkpoint identity, and resuming with another seed is
rejected. The current crossing-cap ceiling is 16. Checkpoints are saved at
completion and after approximately 5% growth (at least 10,000 new states),
which avoids repeatedly writing a large frontier after very little progress.
The scheduling is heuristic: neither a stored-state limit nor exhaustion under
a crossing cap proves inequivalence or primeness.

GCS5 checkpoints retain the actual predecessor traces, choice cursors,
deferred branches, depth-burst state, and next side. Raising the state budget
continues the same search. Raising the crossing cap reopens all stored nodes.
Lower budgets/caps are rejected. GCS2–GCS4 files belong to earlier search versions and must be kept with their
binaries; they are not rewritten or silently converted.

A connection certificate contains two forward traces from the input diagrams
and one named involution taking the right terminal diagram to the left. The
verifier checks every move site, exterior region, intermediate diagram, step
index, endpoint, and final transformation. The certificate format remains
compatible with the previous verifier. Deduplication changes search storage,
not the meaning of a proof certificate.

For independent jobs, use the supervisor:

```
python3 tools/run_focused_search.py --binary target/release/gauss_connect \
  --jobs jobs.tsv --run-dir focused_run --workers 8 --crossings 9 --states 200000
```

Add `--legacy-verifier PATH` for a second replay with a retained earlier binary.
The supervisor pins copies of the input, binary, and runner; writes atomic
progress; and independently replays every connection before reporting
`connected_verified`. It imposes no time or RSS cutoff. `--resume` with the
same run directory preserves connected jobs and continues unfinished ones.
Inspect the recorded process IDs as well as progress before claiming a run is
still active. A verified connection still needs a separate, provenance-preserving
import into the classification checkpoint.

## Shared lookup against known diagrams

Planar searches can optionally publish visited diagrams to a local shared
index. The index compares the exact all-eight-involution orbit inside a
partition, while excluding only the querying component. A matching partition
or invariant value is never treated as component ownership or proof by itself:
every hit must pass exact named-symmetry matching and replay of both move
traces before a standard connection certificate is written. Shared lookup is
planar-only; spherical jobs continue to use the ordinary workflow.

Build the static catalogue from a frozen checkpoint/consolidation snapshot.
The builder includes every component in a partition containing a candidate,
including its composite competitors, and records the input hashes:

```sh
python3 tools/build_known_diagram_catalogue.py \
  --checkpoint state.checkpoint --consolidation classified.tsv.consolidation.tsv \
  --gauss-connect target/release/gauss_connect \
  --raw-output known.tsv --output known.orbits.tsv --provenance known.json
```

Each diagram ID must be unique, and its component ID must identify its actual
owner in that snapshot. Include source diagrams and saved target history, not
only representatives. The raw catalogue has this header and four columns:

```
partition<TAB>component<TAB>diagram_id<TAB>gc
```

Enrich each row with the pinned search binary's exact exterior-aware orbit key:

```
target/release/gauss_connect --catalogue-orbits known.tsv known.orbits.tsv
```

The shared service expects the enriched columns `partition`, `component`,
`diagram_id`, `gc`, and `orbit_gc`. Its frozen client configuration uses
schema `shared-partition-clients-v1`; each client binds one job ID and seed,
partition, source component/code, and target component/code. Both root codes
must be exact static catalogue members. The server pins the catalogue and
client-file hashes in its database. Start the local index with:

```
python3 tools/shared_partition_index.py --catalogue known.orbits.tsv \
  --clients clients.json --database shared.sqlite --ready-file endpoint.tsv
```

Use a distinct configured client ID for each focused job. The focused-search
runner accepts `--shared-index endpoint.tsv --shared-client-prefix PREFIX`
with `--shared-clients clients.json --shared-catalogue known.orbits.tsv`;
the prefix is concatenated with each job ID to select its configured client.
The native search accepts its per-job ID with
`--shared-index endpoint.tsv --shared-client ID`. Both options are required
together. The runner's `--resume-from OLD_RUN_DIR` starts a new, separately
pinned run from copied jobs/frontiers when a reviewed binary change is needed;
the original run and its pins remain untouched. A shared hit writes the
ordinary certificate plus a derived jobs manifest whose endpoints are the
actual traced roots, binding replay to the paths used in the search.

Import a verified certificate only into a new checkpoint copy. The planar
importer resolves each endpoint by an exact permitted orbit owned by any
current component source, saved target, or target-history diagram. It requires
unique ownership, distinct components, and equal partition keys, then checks
that native consolidation creates exactly the intended union while leaving
all other records and settings unchanged. It adds the replayed terminals to
the two component leaders' saved histories; it does not assign a label.
Subsequent native consolidation retains the smallest representative and
propagates an existing composite status. The importer rejects missing or
ambiguous ownership even when invariant partitions agree.

Validation:

```
cargo test --release --locked --bin gauss_connect
python3 tools/check_focused_search.py --binary target/release/gauss_connect \
  --output focused_review
```

These checks cover all eight transformations, exterior-region distinctions,
move replay, corrupted certificates, deterministic checkpoint continuation,
crossing-cap increases, and duplicate-orbit rejection on resume.

A portable bundle of the eight successful connections is in
`verification/focused_connections/`. Run `tools/verify_focused_connections.py`
to check all pinned certificates with the compiled verifier.


## Spherical focused connections

The spherical verifier uses a three-column job manifest, with each code encoded as `visits|signs|auxiliary-tail-arcs`. Pass `--sphere` for both search and replay. The verifier checks spherical move rules, every certificate step, the endpoints, and one of the eight allowed orientation transformations.

Build the standalone tools with `cargo build --release --locked --bin gauss_connect --bin import_spherical_connection_cert`. Search and replay a certificate with:

```sh
target/release/gauss_connect --sphere jobs.tsv JOB_ID 12 500000 frontier.gcs6 result.tsv --seed 123
target/release/gauss_connect --verify --sphere jobs.tsv JOB_ID result.tsv
```

`tools/run_spherical_focused_search.py` validates a plan by default; pass `--launch` to start work. It derives the default verifier and output boundary from `--project-root`, supports at most eight one-thread jobs, and confines run output to a child directory of `focused_sphere/runs`. A typical invocation is:

```sh
python3 tools/run_spherical_focused_search.py \
  --jobs jobs.tsv --worklist-manifest worklist.json \
  --run-dir focused_sphere/runs/review_001 --project-root . \
  --max-crossings 12 --state-budget 500000 --parallel 8 --launch
```

For positives, `tools/audit_spherical_connections.py` independently checks Arrow values on every move edge and A-inversion orbit equality. Supply the exact jobs TSV, certificate directory, pinned `gauss_connect` verifier, Knoto-ID 1.4.x Arrow engine, and a new output directory. Rust `--verify --sphere` remains the geometry and path-replay authority; Arrow equality is not a geometry proof. Missing results or bounded exhaustion are unresolved.

To import a verified connection into a separate checkpoint copy, invoke `import_spherical_connection_cert` with the source checkpoint, distinct output checkpoint, jobs TSV, job ID, certificate, verifier path, and SHA-256 pins for the checkpoint, jobs, certificate, and verifier. The importer requires spherical topology and all eight symmetries, checks the exact intended two-component merge, and preserves source records and saved histories. Main-classifier focused-search integration remains deferred; this is an explicit positive-evidence import step.
