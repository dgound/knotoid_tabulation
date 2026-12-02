# Rebuilding the H-curve presentations

Run these commands from any working directory; paths are resolved from this file's package location.

To reconstruct all 36 source presentations and their 36 actual reverse-rotation targets from the pinned extended Gauss codes, and independently audit the geometry, relators, Tietze eliminations, reconstructed relators, and serialized files:

```sh
python3 /path/to/package/proofs/bit7_s5/construction/rebuild_inputs.py \
  --output-dir /tmp/knotoid-hcurve-inputs
```

The output directory contains the 72 generated inputs, a record of source/target codes and hashes in `rebuild_manifest.json`, and the independent checks in `independent_audit.json`. The builder also requires each regenerated input to match its preserved prepared counterpart byte for byte. For the 12 targets whose first safe-Tietze order leaves rank five, it separately generates a seeded low-rank alternative from the same reconstructed H-curve and checks that its original relator rows are unchanged.

To reconstruct the inputs and run the bounded S5 enumeration on all 72 presentations, then verify the full source and target profiles, target permutation, saved target profiles, and five-cycle marginals:

```sh
python3 /path/to/package/proofs/bit7_s5/full_recompute/run_full36.py
```

This requires Python 3 and a C++17 compiler (`c++` by default; set `CXX` to override it). The runner constructs inputs in a temporary directory and uses those generated files for enumeration, including the 12 regenerated low-rank target presentations. It records source results under `full_recompute/fresh_results/`, target results under `full_recompute/fresh_target_results/`, and summaries under `full_recompute/`.

`source_snapshot/` preserves hashes and exact copies of the original extraction, preparation, diagnostic, and alternate-Tietze scripts. The runnable modules alongside this README are portable adaptations with package-relative paths and documented interface changes. The alternate relator-order search follows the preserved `alternate_tietze_targets.py` choices but constructs the reduced presentation from the freshly rebuilt target geometry.
