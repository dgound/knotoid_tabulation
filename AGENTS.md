# Classification conventions

- Treat invariant partitions as candidate groupings only. Equal polynomials
  do not prove equivalence; connect diagrams only by exact permitted
  transformations or justified Reidemeister-move evidence.
- Keep planar exterior-region data separate from the underlying spherical
  knotoid. Distinguish reversal, crossing switch (`mir`), projection
  reflection (`sym`), and their compositions.
- Keep the smallest representative under `compare_gc` in each connected
  component. Report only `prime`, `candidate_prime`, `not_prime`, or
  `composite`; `not_prime` means operationally discarded/nonselected and is
  not a synonym for composite.
- When a candidate component connects to a composite component, label the
  merged component `composite` and retain its smallest `compare_gc`
  representative. An imported known-prime result remains valid when unrelated
  unconnected competitors are later added to the same partition.
- Search exhaustion and equal invariants settle no unresolved pair. Promote a
  candidate to operational `prime` only under the complete-inventory and
  certificate-screen conditions documented in `README.md` and
  `CLASSIFICATION.md`; this is not a mathematical non-compositeness proof.
- Never classify a diagram `composite` from the historical syntactic split
  screen alone. Require an exact planar split and two factor records with
  verified nontrivial invariant keys from the byte-pinned factor sidecar.
  Without a certificate, retain search eligibility and treat a positive
  legacy screen only as a current-representative advisory against automatic
  `prime` promotion.
- Treat historical heuristic composite markers and checkpoints using prior
  classifier settings as untrusted; start a fresh checkpoint when the
  classifier settings version changes. Pin factor-sidecar bytes exactly on
  every resume.
- Preserve input, checkpoints, and supplied sidecar bytes. Make changes
  reviewable, avoid importing conclusions from private notes, and do not add
  `Co-authored-by` trailers.

## Deferred work: Possible optimization

The user deferred automatic integration of the focused-search improvements into
the main classifier. See [Possible optimization](docs/POSSIBLE_OPTIMIZATION.md).
Remember this as a proposal; do not implement it unless the user asks to proceed.

## Spherical reproduction workflow

For a fresh classification reproduction, follow [REPRODUCTION.md](REPRODUCTION.md)
and the spherical notes in [SPHERICAL_REPRODUCTION.md](SPHERICAL_REPRODUCTION.md).
Generate every diagram from the Rust source and evaluate it with the pinned
Knoto-ID engine before classification. Keep raw inputs, evaluator outputs,
source maps, factor sidecars, logs, and manifests with each run. Do not import
catalogue labels or check in generated classification input tables, reports,
or checkpoints. Preserve the exact factor-sidecar bytes when resuming; missing
factor evidence is inconclusive.
