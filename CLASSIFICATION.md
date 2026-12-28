# Bounded classification and affine separation

The Rust `knotoid` executable searches for smaller representatives and records
separation data. Stopping does **not** certify mathematical primeness or a
complete classification.

## Input and commands

For the [spherical format](SPHERICAL_REPRODUCTION.md), use `--sphere`.
Planar input is tab-separated with three extended Gauss-code fields (visits, signs,
exterior-region arcs), one or two precomputed invariant/partition fields,
and a status. Five- and six-column files are accepted. The generator's raw
three-column output needs partition and status columns before classification.
Partition labels are taken as supplied, not recomputed or certified.

From the repository root:

```sh
cargo build --release --locked --bin knotoid
target/release/knotoid classify candidates.tsv 100 8 42 --max-rounds 20 --max-seconds 600 --involution
target/release/knotoid classify candidates.tsv 100 8 42 --max-rounds 40 --max-seconds 600 --involution --resume
target/release/knotoid classifydet candidates.tsv 2 200000 inv --checkpoint deterministic.checkpoint --output deterministic.tsv
target/release/knotoid classify candidates.tsv 100 12 42 --rules-budget 200 --rules-only --checkpoint rules.checkpoint --output rules.tsv
target/release/knotoid classify candidates.tsv 100 12 42 --minimality lower-reference.tsv --checkpoint branch.checkpoint --output branch.tsv --resume
```

Random positional arguments are `FILE DEPTH CROSSINGS [SEED]`; the crossing
cap is an absolute crossing number and cannot be below any input diagram's
size. Depth counts sampled steps; a finite remove-only descent follows.
Deterministic arguments are `FILE EXTRA NODES [inv]`: `EXTRA` counts actual
crossings above each input diagram, and `NODES` bounds expanded states.

Both search strategies support `--name value` and `--name=value` for valued options:

| Option | Default / meaning |
|---|---|
| `--max-rounds N` | 100 random, 1 deterministic; total completed rounds across resumes |
| `--stall-rounds N` | 3 random, 1 deterministic; unchanged unresolved count; 0 disables |
| `--max-seconds S` | No time budget by default; finite nonnegative seconds per invocation |
| `--checkpoint PATH` | `FILE.checkpoint` |
| `--output PATH` | `FILE.classified.tsv` |
| `--affine-max-size N` | 8; check unresolved bins of size 2 through N; 0 disables |
| `--resume` | Restore an existing checkpoint |
| `--involution` | Include all eight permitted transformations |
| `--complete-through N` | Record the asserted complete candidate inventory scope through N crossings; required for `prime` output. |
| `--minimality FILE` | Attach a pinned lower-crossing sidecar and skip search only for certified active orbit singletons |
| `--known-primes FILE` | Attach an exact, byte-pinned list of established prime diagrams, matched by exact Gauss-code orbit under all eight permitted transformations |
| `--factor-invariants FILE` | Pin exact factor records used to certify planar composite splits; changing bytes requires a fresh checkpoint |
| `--attach-known-primes` | Explicitly attach a known-prime sidecar while resuming a copied checkpoint whose other settings match exactly |
| `--rules-budget N` | 0 (disabled); maximum local-rule applications per unresolved component before bounded search |
| `--rules-only` | Run the component rule pass and stop before bounded search; requires positive `--rules-budget` and `classify` mode |

Without `--involution`, searches and affine signatures still include identity,
mirror, reversal, and mirror-reversal; this is not an oriented-only mode.
Deterministic mode performs one pass rather than repeating the same bounded
search. To change its search bounds, start a new checkpoint. `--max-rounds 0`
can compute initial affine signatures without running reductions.

When enabled, the local rules pass runs once per component at the start of
each invocation, before affine refinement and bounded rounds, including on
resume. It does not consume random state or advance the completed-round count.
A successful target joins into that component; a bounded miss stays eligible
for the ordinary search unless `--rules-only` was supplied. `--rules-only`
stops with `rule_pass_finished` (or `time_budget` if the deadline expires),
leaving misses unresolved. The pass records its rule template, target
transformation, and application count in component diagnostics; it does not
save the full move path.
Enabling rules adds their version and settings to the checkpoint identity, so
resuming with a different rules budget is rejected. `--rules-only` controls
only where the current invocation stops; it is not pinned in the checkpoint.
A later resume can omit it and continue into random rounds from the same
completed-round count. Neither a completed pass nor a bounded miss certifies
primeness or complete classification.

Time limits are cooperative: the search checks deadlines at steps/expansions,
and new records are skipped after the deadline. Parsing, individual operations,
checkpoint writes and final output can extend wall time beyond the budget.

## Results and recovery

The original input is never overwritten; output/checkpoint paths must be
distinct from it. New search results distinguish:

- `reduction_found`: a smaller target was found and the row becomes `reduced`.
- `random_budget_exhausted`: sampled search found no reduction.
- `bounded_graph_exhausted`: the implemented bounded move search exhausted its queue.
- `node_budget_exceeded` or `time_budget_exceeded`: the search was interrupted.

The last four leave the row internally `unresolved`. Main and status report
columns use only `prime`, `candidate_prime`, `not_prime`, and `composite`.
Unverified legacy `prime` and active search rows report as `candidate_prime`;
only an exact factor certificate supplies `composite`. A discovered
reduction reports `not_prime` under the operational representative convention:
the source row is excluded in favor of a smaller representative. This does not
mean that the row was proved composite. Search targets are saved, but complete
Reidemeister paths are not yet recorded or independently replayed. Diagnostics
may retain technical search and frontier states as evidence; those are not
classification labels.

Binary V2 checkpoints include exact original input bytes, search settings,
seed (in settings), completed round and stall count, all record statuses and
diagnostics, targets, and cached affine signatures. They are atomically
replaced after initialization and rounds. Resume rejects changed input,
search parameters, symmetry mode, or affine configuration. Round/time/stall
budgets may be changed. Interrupted runs restart from the last saved state;
mid-search BFS queues and random-walk positions are not saved. Files contain
full snapshots, so checkpoint I/O and storage scale with the corpus size.

`--minimality` accepts a tab-separated sidecar with a metadata preamble and
one row per input row. Its header is
`row, gauss_code, crossing_signs, exterior_arcs, partition, orbit_key,
minimum_crossings`. The reader requires schema `knotoid-minimality-v1`, lower
reference bound 5, eight symmetry images, the exact Laurent-key and engine
identifiers, and a SHA-256 reference id. Row indices must be ordered and
unique; the three Gauss-code fields and partition must exactly match the input
or checkpoint. `orbit_key` is a SHA-256 digest. Only `minimum_crossings=6`
certifies a six-crossing minimum. `0` records a lower-reference polynomial
match; it is inconclusive about equivalence and does not change the row status.

The sidecar's exact UTF-8 contents are embedded in checkpoint settings. A
sidecar can be attached once when resuming a checkpoint with the original
settings; subsequent resumes must use byte-identical contents. The intended
workflow is to copy the prior checkpoint to a new branch before attaching the
sidecar. This avoids changing an existing long-running checkpoint. The full
sidecar is repeated in each saved snapshot, so checkpoint size and write cost
increase by roughly the sidecar's size.

`--known-primes` accepts the `knotoid-known-primes-v1` TSV schema with
`catalog_status=prime`, `scope=prime_rows_only`, `symmetry_images=8`, a
64-character source-catalog SHA-256, an entry count, and columns
`name, gc1, gc2, gc3`. Matching checks exact permitted symmetry orbits among
component source diagrams and saved targets. Polynomial values do not transfer
the status. The matched component's smallest `compare_gc` representative is
reported as `prime`; its other members remain operational aliases, and other
components in the same partition continue searching. Only a certified factor
witness conflicts with an imported prime; an uncertified legacy screen result
does not reject it. The original checkpoint is
copied byte-for-byte to `.pre_known_primes_import` before an explicit attach.
Later resumes use `--known-primes FILE` without the attach flag and require
identical sidecar bytes. For a round-10,000 checkpoint, `--max-rounds 10000`
sets the existing total round limit and runs no additional search round.

Certified six-crossing minima are stored independently of `reduced` and
`composite` statuses. Among active rows (`unresolved` or
`minimal_singleton`), a certified minimum becomes `minimal_singleton` only
when its canonical `orbit_key` occurs once. That status means an active-orbit
singleton with certified crossing minimum; it makes no primeness claim.
Before assigning that status, exterior validation and the legacy split screen
run on each active row. A positive without a factor certificate remains an
advisory search flag and blocks automatic `prime` promotion while it applies to
the current representative. Only a certificate from the pinned factor data
marks a component `composite`.
Rows sharing an orbit key retain the bounded search, including its
same-crossing lexicographic target checks. Affine refinement and its comparison
summary also group by `orbit_key` when the sidecar is attached, while output
continues to show the original partition. The additional
`FILE.classified.tsv.minimality.tsv` reports each row's minimum, orbit key,
reference id, and result.

Output files:

- `FILE.classified.tsv`: original diagram/partition fields and current status.
- `FILE.classified.tsv.diagnostics.tsv`: row number, status, search outcome,
  expanded-step/node count, and escaped smaller target when found.
- `FILE.classified.tsv.affine.tsv`: row number, original partition, bucket,
  and exact joint orbit signature. Bucket numbers are local to that report.

The classified TSV alone is not a substitute for its checkpoint: it lacks
cached evidence and continuation state.

## Affine separation

The module implements exactly W1 over F3 and W2 over F5 from
the accompanying note [docs/AFFINE_COLORING_PROOF.md](docs/AFFINE_COLORING_PROOF.md).
It validates the planar face structure and exterior region, solves the
linear equations, and projects to the five distinguished colors. Its exact
signature is a canonical affine subspace with uniform multiplicity recorded
as the exponent `d-r`, representing `q^(d-r)`. It does not enumerate `q^d`
colorings or use a hash as proof of signature equality.

W1 and W2 are paired **before** taking the sorted set over the permitted
four/eight transformations. Unequal joint orbit signatures prove separation
under that same equivalence relation; equal values remain unresolved.
Computations run before search and after rounds on eligible small partitions
and are cached by diagram. The original partition labels are retained.
Different buckets within a tested partition are certified distinct; the
summary counts only comparisons within eligible input partitions, not all
pairs in the corpus. Affine results never merge candidates or promote them
to prime, and do not terminate their independent search for smaller diagrams.

A global certified stopping rule still requires justified input coverage,
verified equivalence assignments, treatment of composite exclusions, and
separation of every retained representative pair. The specialized signed-height,
tangle, and S5/S6 reversal proofs are not automated here. No full six-crossing
classification run has been performed as part of this change.

## Validation

```sh
cargo test --locked
```

Tests cover search budgets and crossing limits, checkpoint replacement and
truncation, exact resumed/uninterrupted round agreement, input protection,
status meanings, symmetry handling, affine separation and non-merging. Rust
signatures are compared with 192 exact independent Python evaluations on all
12 published inputs and eight transformations in both fields. Zero-crossing
and all four oriented R1 controls are also checked. Regenerate the fixture:

```sh
python3 tests/fixtures/build_affine_fixture.py
```

On this machine the default `cc`/`xcrun` launcher has an architecture mismatch.
The checks and build succeeded with these command-local environment settings:

```sh
cargo test --locked
```

Validation of this change passed 25 targeted tests. A release smoke run on the
12 published five-crossing inputs preserved its input, retained all 12 rows,
and resumed successfully. With `--affine-max-size 12`, the joint signatures
excluded 56 of 66 comparisons in their common test partition; all six original
pairs still tied, as expected when reversal is included. These smoke checks
are not a new classification of the full generated corpus.

## Unified component classifier

`classify` and `classifydet` use the same component classifier. They differ only
in search strategy: `classify` samples bounded random walks, while
`classifydet` performs a bounded deterministic graph search. The historical
`--consolidate-targets` option is accepted as a compatibility alias and does
not select another algorithm.

The engine accepts rows at any crossing count. It joins rows only when source
or saved target diagrams match under the selected permitted symmetries; equal
invariants never imply equivalence. Each component keeps the smallest known
representative under the original `compare_gc` ordering, and all other source
rows in that component report `not_prime` under the operational representative
convention. Lower-crossing source rows remain in the same partition and search.
A component represented by the crossing-free diagram reports `not_prime`
on either surface and needs no further search. The consolidation report
retains the representative even when the row report shows the source code.

`--complete-through N` records the user's assertion that the supplied input is
the complete candidate inventory through N crossings. In the absence of an
imported proof, a nontrivial singleton or separated component remains
`candidate_prime` without this flag. In the plane the flag enables promotion
to `prime` for such a component if the representative has at most N crossings
and the composite screen leaves no outstanding split. Spherical runs keep
these representatives as `candidate_prime` pending the separate primeness
argument in Section 6.1 of the manuscript. This is an operational label under the stated inventory scope, not a
standalone proof of mathematical primeness. The legacy `is_composite` screen
is advisory only. A positive result without factor evidence is not a composite
classification; a negative result does not prove non-compositeness. The
certificate sidecar records exact normalized factor codes and nontrivial
invariant keys, and its bytes are pinned in checkpoint settings. Older
checkpoints with the former heuristic composite marker cannot be resumed under
the certificate-based classifier.

`--factor-invariants` accepts a UTF-8 TSV file of at most 256 MiB beginning with
`#schema=knotoid-factor-invariants-v1`, a 64-hex `#source_sha256`,
`#max_crossings=N`, and columns `gauss_code`, `crossing_signs`,
`exterior_arcs`, `loop_arrow_key`, and `dbc_key`. A factor counts as
nontrivial when either canonical invariant key differs from its trivial value.

Minimality and pair-separation sidecars are optional refinements. The existing
minimality sidecar format remains an adapter for its pinned six-crossing
certificates. Pair separation evidence must use the same four/eight-image
symmetry scope selected by `--involution`. Saved targets remain computational
evidence and are preserved in the V2 checkpoint diagnostics; the engine does
not claim they are independently replayable move certificates. Resume requires
matching input, settings, and pinned sidecar bytes. A matching legacy V2
checkpoint using the previous classifier settings must be restarted with a
fresh checkpoint. Heuristic composite markers from older checkpoints are not
certificates and are ignored.

The historical Python classifier in the source repository is outside this
portable Rust package. This crate was copied from source commit
`c1c870c57ecd3be4d52d019fadd886796e5c1d56`.
