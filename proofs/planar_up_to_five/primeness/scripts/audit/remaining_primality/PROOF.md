# Scratch proof record: 142 additional planar primes

This records an intermediate stage. See [RESULTS.md](RESULTS.md) for the completed 1,137-entry coverage and the later certificates.

This is a finite proof record for the 142 new entries reviewed in
[`verified_new_proofs.json`](verified_new_proofs.json). It does not change the
authoritative catalogue labels. It makes no claim about entries outside the
listed 142, and finite searches below are evidence only for the exact saved
paths and polynomial calculations.

## Scope and count

The audit had 875 entries covered by earlier evidence. This record adds 142:

- 106 planar entries whose spherical images are one of seven newly certified
  spherical primes: `4_2`, `4_5`, `5_3`, `5_4`, `5_5`, `5_8`, and `5_15`.
- 36 planar entries whose spherical images have saved products of two
  nontrivial factors; the factors are connected by verified spherical paths
  to the certified seeds `2_1`, `3_1`, or `3_2`.

Thus 1,017 of 1,137 catalogue entries are covered by the old and new evidence,
leaving 120 pending. The machine-readable names, cases, and replay summaries
are in [`verified_new_proofs.json`](verified_new_proofs.json).

## Seven new spherical-prime references

For each of the seven reference diagrams, the saved certificate records a
single crossing change to an exact spherical diagram with an explicit path to
the trivial diagram. Its normal double-branched-cover polynomial differs from
the trivial value `v`, so the reference itself is nontrivial. Therefore its
spherical unknotting number is one. Baker, Buck, O'Donnol, Moore,
and Taylor, Corollary 1.4 of *Primality of theta-curves with proper
rational tangle unknotting number one*, implies that a spherical knotoid with
unknotting number one is prime. The exact crossing changes and trivial paths
are stored in [`switch_paths.json`](switch_paths.json), with source bindings in
[`switch_path_bindings.json`](switch_path_bindings.json); their independent
replay is recorded in `verified_new_proofs.json`.

The seven normal or reverse-normal reference entries are planar prime by
normal uniqueness and spherical primeness. For the other 99 listed planar
entries, use the prime-spherical obstruction below. The verified spherical
paths establish spherical identification only; no spherical bridge is asserted
to be a planar equivalence.

## Prime-factor divisibility obstruction

Write `P_K(A,v)` for the normalized double-branched-cover polynomial, with
`P_trivial=v`. For a normal diagram `N`, set `Q_N=P_N/v`. The local branched
cover and bracket argument in
[`../invariant_products/PROOF.md`](../invariant_products/PROOF.md) proves, for
the project's stated admissible planar product convention,

`P_(A·B) = P_A Q_B`

when the joining factor `B` is normal; the reversed placement gives the same
statement for a reverse-normal joining factor. This is the normalized form of
`v P_(A·B)=P_A P_B`. Reversal does not change the associated unoriented
covering knot. The one-branch-point disk argument yields the local connected
sum; see the detailed derivation in [the local product proof](../invariant_products/PROOF.md#local-product-formula).
We use no product convention beyond the one specified in that
proof note.

Now let the spherical image `S` of a planar diagram `K` have its complete
spherical prime factorization `S_1 ··· S_r`. Turaev's normality and normal
uniqueness results in Section 3.2, together with the unique prime expansion in
Theorem 4.2 of *Knotoids*, imply the following. In any nontrivial admissible
planar product of `K`, choose the normal or reverse-normal joining factor `N`.
Planar nontriviality of this normal factor implies spherical nontriviality;
normal uniqueness identifies its spherical type with its normal
representative. Consequently its spherical prime expansion contains at least
one of the `S_i`. Applying the local product formula to their normal
representatives gives `Q_N` as the product of the polynomials of those prime
factors. The product formula for `P_K` then makes the
corresponding `Q_(S_i)` a Laurent-polynomial divisor of `P_K`.

Hence, if exact division fails for every `Q_(S_i)`, no nontrivial admissible
planar decomposition exists and `K` is prime under this product convention.
This is only a necessary-condition obstruction: divisibility would not prove
that a decomposition exists. Reversal leaves `Q` unchanged; the mirror and
reflection involutions in the saved factor identifications can
also present the factor polynomial with `A` replaced by `A^-1`. Accordingly,
the finite screen checks both `Q(A)` and `Q(A^-1)` for each factor. These
checks exhaust the recorded allowed choices because the invariant is that of
the unoriented covering knot, with the recorded reflection acting by this
Laurent-variable inversion.

For the 36 composite-image cases, each saved terminal product has two
nontrivial factor codes. Verified move paths identify those factors with
`2_1`, `3_1`, or `3_2`, each independently certified spherical prime in
[`../height_closure/PROOF.md`](../height_closure/PROOF.md). Thus their complete
spherical prime factorizations are explicit. The exact polynomial replay
checks every candidate prime factor and its mirror: all 36 cases fail
both divisions for both factors (144 nondivisibility checks). The factor codes,
paths, and bindings are recorded in [`factor_paths.json`](factor_paths.json),
[`factor_path_bindings.json`](factor_path_bindings.json), and the
`factor_divisibility_checks` field of
[`verified_new_proofs.json`](verified_new_proofs.json). The independent replay
is summarized in the same JSON file.

The seven references and the 99 applications of the prime-spherical
obstruction account for 106 planar entries. The
36 two-factor cases use the complete-factorization version just proved.

## Evidence boundary and references

The complete new name sets and source hashes are in
[`verified_new_proofs.json`](verified_new_proofs.json). Exact move traces and
polynomial outputs can be inspected in the linked JSON artifacts above. No
catalogue status was edited. No bounded search result, invariant match, or
failed finite search is used as a primeness proof; only the cited theorems,
verified explicit paths, and exact polynomial obstruction enter the argument.

- V. Turaev, [*Knotoids*](https://arxiv.org/abs/1002.4133), Section 3.2 and
  Theorem 4.2.
- K. L. Baker, D. Buck, D. O'Donnol, A. H. Moore,
  and S. Taylor, [*Primality of theta-curves with proper
  rational tangle unknotting number one*](https://arxiv.org/abs/2201.08213),
  Corollary 1.4.
- The local product formula and its admissibility boundary are set out in
  [`../invariant_products/PROOF.md`](../invariant_products/PROOF.md).
