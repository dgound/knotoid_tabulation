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
rejected. The current crossing-cap ceiling is 14. Checkpoints are saved at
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
