# Current primality proof overlay

**Status: all 1,137 of 1,137 catalogue entries are covered by independently verified arguments. The 262 cases beyond the earlier 875-entry stage are now resolved under the admissible planar-product convention.**

The scope is catalogue-entry coverage under the established admissible planar-product convention. No historical catalogue prime label is used as a premise, and no failed or inconclusive search is treated as a proof. These counts do not assert that all catalogue entries represent pairwise distinct isotopy classes.

| Verified stage | Additional entries | Running total |
| --- | ---: | ---: |
| Previously verified primeness | — | 875 |
| New unknotting-number-one references | 106 | 981 |
| Complete spherical-prime-factor DBC divisibility | 36 | 1,017 |
| Endpoint-branched prime-lift argument | 41 | 1,058 |
| Positive-lift and sharp Alexander-genus arguments | 55 | 1,113 |
| Bridge-number / two-bridge factor obstruction | 24 | 1,137 |

The verified stage records are [`verified_new_proofs.json`](verified_new_proofs.json), [`verified_lift_proofs.json`](verified_lift_proofs.json), [`verified_positive_alexander.json`](verified_positive_alexander.json), and [`verified_bridge_primality.json`](verified_bridge_primality.json). The proof notes are [`PROOF.md`](PROOF.md) for the first 142 additions, [`LIFT_PROOF.md`](LIFT_PROOF.md) for the next 41 and 55, and [`BRIDGE_PROOF.md`](BRIDGE_PROOF.md) for the final 24.

The bridge-number route uses successful three-seed Wirtinger sequences only as upper bounds; a separate finite Alexander/Jones exclusion rules out every two-bridge factor product. The exact lift reconstructions and independent verification are in [`verified_bridge_primality.json`](verified_bridge_primality.json); discovery data are in [`wirtinger_bridge_screen.json`](wirtinger_bridge_screen.json). The added stages total $106+36+41+55+24=262$, bringing the previously verified 875 to 1,137.

All four independent verifiers can be rerun under the required 256 MiB / 120-second wrapper from this directory:

```sh
bash run_bounded.sh verify_new_proofs.py
bash run_bounded.sh verify_lift_proofs.py
bash run_bounded.sh verify_positive_alexander.py
bash run_bounded.sh verify_bridge_primality.py
bash run_bounded.sh finalize_coverage.py
```

The final reconciliation passed: [`complete_prime_coverage.json`](complete_prime_coverage.json) accounts for every authoritative catalogue name exactly once, with one provenance record per entry and 31 source hashes. Its checks confirm that the four additions are disjoint and cover precisely the original 262 cases. The manuscript TeX, included calculations, PDF, and authoritative catalogue retain their baseline hashes. No catalogue labels or manuscript files were changed.
