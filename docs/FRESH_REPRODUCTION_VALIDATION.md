# Validation of the bounded reproduction driver

## Current workflow

The three-crossing smoke runs generated 2,240 planar and 572 spherical
diagrams with both orientations. The raw codes and polynomial evaluations
matched the corresponding rows of the complete input reconstruction for the
[Zenodo package](https://doi.org/10.5281/zenodo.25616435). We compared rows
with multiplicity, allowing the order of the outer regions to vary.
The prepared lists contained 45 and 5 diagrams respectively.

The current verifier replayed the eight focused planar certificates and
the 31 primary and two supplementary spherical certificates in this repository.
The [spherical move check](../SPHERICAL_REPRODUCTION.md#check-the-spherical-moves-independently)
gave equal oriented arrow polynomials at both ends of all 93,242 edges
among 40,921 diagrams.

## Earlier bounded runs

Validation run on 2026-12-05 from fresh source archives. The Rust generator
and classifier binaries were built from commit
`b591af0d2f7eb24e6f5da8b204cec6bd7c8f29fb`; the external
Knoto-ID engine and DBC adapter used Knoto-ID commit
`0c9779d156f8f04689edc33a47b49b4d1758ea24`. Builds were native ARM64 on
Apple Silicon with Rust/Cargo 1.94.0, CMake 3.29.3, AppleClang 21, and Boost
1.88.0. The run used the reproduction driver and evaluator available on that date. A Python audit hook guarded Python reads, rejecting access to the
maintained checkout; the run used source code staged from the clean archive
and fresh run directories.

The native DBC adapter passed all 2,240 rows generated through three planar
crossings, producing one polynomial per input row. The independently
generated planar three-crossing run also matched all 2,240 reference rows,
including both loop-arrow and DBC values. The reference comparison was
performed only after fresh generation and evaluation.

The two larger bounded runs completed every pipeline stage:

| Space and range | Raw diagrams | Prepared candidates | Stages passed | Search settings |
| --- | ---: | ---: | ---: | --- |
| Planar through 5 crossings | 823,904 | 3,258 | 5/5 | 1 round, depth 20, 8 crossings, 30 second search budget |
| Spherical through 6 crossings | 2,388,060 | 1,861 | 4/4 | 1 round, depth 20, 8 crossings, 30 second search budget |

Both generators ran without `--unique`, so the raw counts include reversal
duplicates. Candidate counts are physical headerless rows. The runs used seed
42, eight workers, and a 10-second per-diagram invariant timeout. The planar
stages were generation, evaluation, preparation, factor-sidecar generation,
and classification. The spherical stages were generation, evaluation, exact
sphere preparation, and classification. Each reported stage exited
successfully. The evaluator recorded all input rows and passed its
crossing-free normalization check.

These checks validate the fresh generation-to-classifier pipeline and its
bounded execution. The classifier runs had deliberately small search budgets;
they did not resolve every candidate pair and do not establish a complete
classification, equivalence, inequivalence, or mathematical primeness. The
separate proof packages and their recorded validation remain unchanged.

Selected artifact hashes:

- Planar raw rows: `c3201fb0e5f226c19d4f3dd5e9e7fa73e21bd27e79e69ba772cc71a66e33c7b3`
- Planar evaluated table: `5bfa10f13a18c656487fb0a5816aaca6f711a9cabe28b2aaa6172c3d64a00934`
- Spherical raw rows: `174791afa1f5e62ead0bca244c605dcecab2a9acab4f296ed9a27ebc461d2979`
- Spherical evaluated table: `abadd0d5c4d34bb6fbfb2947e2aedda73c6bbbd7e56130bbe71184e50780772d`
- Knoto-ID executable: `5a8bf76a70c2c1c4f7ecc93b18d99fe2ee69ee8d43e2378d92cb57a0e4d0b903`
- DBC adapter: `b5c8be4560eb2cb294a951a2b745234f8d85c893ed1c3d4e502ca6fb3fa16949`
- Rust classifier: `e323596a837974c7c3b506d42c40a2a72cf4b7270bcca86b5352d1be167c80e1`
- Rust generator: `83271a4c49e20bc8566b8538f93851092d69380a680d4c5e83f19a8dfb5cc65f`
- Rust sphere preparer: `7d6d0604dba013185d0e4c47f871fc5ae3baca4e3dae81f1f29db29d871053d0`

The separate DBC adapter smoke tests also checked the empty diagram, an RI
diagram reduced to the empty diagram, and a one-crossing planar diagram with
a different exterior region. The 12 targeted unit tests for the reproduction
driver and evaluator passed.
