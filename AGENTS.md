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
  composite-screen conditions documented in `README.md` and
  `CLASSIFICATION.md`; this is not a mathematical non-compositeness proof.
- Preserve input, checkpoints, and supplied sidecar bytes. Make changes
  reviewable, avoid importing conclusions from private notes, and do not add
  `Co-authored-by` trailers.
