# Independently verified divisibility results

The independent verifier passed for all 859 catalogue entries in scope: 41
were divisible by the polynomial of the corresponding normal diagram and 818
were nondivisible.
Among those 818, 506 non-seed catalogue entries matched one of the 20
certified spherical-prime seed components. By the obstruction in
[`PROOF.md`](PROOF.md), these 506 entries are prime under the stated
admissible planar product convention. The remaining 312 nondivisible entries
in this set did not match a certified seed component.

Combined with the 278 entries covered by the spherical-trivial criterion and
the 20 disjoint spherical-prime seeds, this gives 804 of 1,137 catalogue
entries covered by these arguments. The other 333 are not yet covered by
these arguments: 21 endpoint-exterior cases and 312 nonnormal cases. This is
coverage of catalogue entries, not a list of unresolved isotopy comparisons;
it makes no claim that the entries are distinct isotopy classes.

The saved independent result is [`verified_independent_divisibility.json`](verified_independent_divisibility.json).
The 20 seed certificates are in
[`../height_closure/certified_spherical_seeds.json`](../height_closure/certified_spherical_seeds.json),
and the earlier 278 criterion matches are in
[`../verified_sphere_trivial.json`](../verified_sphere_trivial.json).

The primary audit and independent verifier ran with a 256 MiB address-space
cap, 120 second CPU cap, and 120 second wall timeout. The primary run took
1.765 seconds and reported
28,094,464 bytes peak RSS (about 27 MiB); the independent verifier took 0.699
seconds. The VM was stopped after the run. See
[`bounded_run.log`](bounded_run.log) and
[`STOPPED_MEMORY_INCIDENT.md`](../STOPPED_MEMORY_INCIDENT.md) for the resource
guard and incident record.

## Spherical-image connection update (2026-11-29)

The earlier 804/1,137 finite proof pass above is retained as the dated baseline. A separate audit selected 143 disjoint entries and independently verified spherical-image connections for all of them: 71 reach a spherical-prime reference, 36 reach a spherical-composite reference, and 36 reach an endpoint reference whose primeness remains pending. No target remains unconnected. Combining the 71 prime-reference connections with their independently checked DBC nondivisibility applies the existing admissible-product primeness criterion and raises coverage to 875 of 1,137, leaving 262 outside these proofs. The verifier explicitly checks that the additional names are disjoint and nondivisible. The 36 spherical-composite references and 36 pending endpoint references still require planar primeness arguments.

This is a spherical-image result, up to the permitted involutions; it does not change planar catalogue labels or assert planar equivalence. See [`../missing_connections/README.md`](../missing_connections/README.md), [`../missing_connections/paths.json`](../missing_connections/paths.json), and [`../missing_connections/verified_connections.json`](../missing_connections/verified_connections.json). The verified path file SHA-256 is `d15f9520f28fefb6375577348959d15ead3450b603a4489f33197ab2938d7b74`. The path-building peak RSS was 97,087,488 bytes under a hard 256 MiB address-space limit and 120-second CPU limit in the 2 GiB Podman VM.
