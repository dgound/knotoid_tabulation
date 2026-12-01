# Possible optimization

**Status: deferred; not implemented in the main classifier.**

The user asked to remember this proposal under the name “Possible optimization”
and explicitly decided not to implement it yet. Revisit it only when the user
asks to proceed. The separate focused-search improvements already exist;
their automatic integration into `classify` is the deferred work.

## Proposal

- Keep the inexpensive broad search initially. Consider preferring crossing
  insertions that immediately enable RIII, while retaining other choices and
  useful temporary RI insertions.
- Automatically use focused connection searches for stalled, small invariant
  partitions, especially those with two remaining components. The trigger and
  thresholds have not been decided.
- Reuse the focused search's involution-aware state deduplication, deeper
  exploration with deferred branches, reproducible move-order seeds, and
  resumable frontiers. Respect the classifier's selected involution convention.
- Record and replay full move certificates before merging components. Retain
  the smallest `compare_gc` representative and the existing composite
  propagation and four-label rules. Equal invariants and search exhaustion do
  not prove equivalence, inequivalence, or primeness.
- Expose this through the existing `classify` command using shared Rust search
  and verification code. Avoid a second classification pipeline or manual
  certificate imports in the normal workflow.
- Coordinate both stages through one worker pool. Keep the main classifier's
  round checkpoints; apply the large-frontier saving policy to focused jobs.
  Pin search settings and preserve checkpoint continuity and provenance.

## Assessment before implementation

The main classifier already has seeded randomness, parallel workers, and
involution-aware consolidation. Those do not need to be added again. Its
ordinary search currently seeks smaller representatives and does not retain
the focused frontiers or complete replayable move paths.

Scoring possible insertions costs more than sampling a single random move.
Benchmark the combined approach on representative six-crossing partitions
before making the heavier search a default for every component. Compare
elapsed time, memory, and verified connections, including easy cases as well
as stalled partitions. Keep successful certificate replay and unchanged
classification semantics as validation requirements.

Existing implementation and evidence:

- [Focused search](../FOCUSED_SEARCH.md)
- [Replayable connection certificates](../verification/focused_connections/README.md)

This note records a proposal, not authorization to implement or launch it.
