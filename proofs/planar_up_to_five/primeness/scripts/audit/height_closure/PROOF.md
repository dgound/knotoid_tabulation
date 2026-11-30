# Spherical-prime seed certificates

This note records the reviewed argument for the 20 entries in
`certified_spherical_seeds.json`. It uses the exact diagrams and independently
verified closure certificates referenced there; it does not use historical
catalogue prime statuses as evidence.

## Height-one entries

Turaev's complexity $c(k)$, the minimum number of intersections of a shortcut
with a spherical knotoid, is additive under product (Theorem 4.3), and
$c(k)=0$ exactly for knot-type knotoids. The explicit one-crossing shortcuts
give height at most one. The planar invariants distinguish each diagram from
the trivial one; since these diagrams are normal, their spherical knotoids are
nontrivial (Turaev, Section 3.2). To conclude height exactly one, we must also
exclude height zero, which the closure arguments below do for each group.

For the first eight entries, the under-closure has an explicit Reidemeister
reduction to the unknot. A height-zero representative is knot-type and equals
its closure, so this unknot closure would make the spherical knotoid trivial,
contrary to the planar-invariant distinction. Thus its height is exactly one.
A nontrivial knot factor would have to occur in that closure, which is
impossible. Additivity of height then rules out a product of two nontrivial
spherical knotoids. The closure reductions were independently replayed: 34
moves total (14 R1, 14 R2, 6 R3), with no failures.

For the next eight, the two ordered closures are different, so a height-zero
(knot-type) representative is impossible; together with the one-crossing
shortcut this gives height exactly one. The recorded Reidemeister path turns
one closure into a connected prime alternating diagram, hence an actual prime
knot $J$ by Menasco's theorem as stated in Purcell, Corollary 11.19. If a
nontrivial knot factor existed, it would have to be $J$; the other closure
would therefore have to contain $J$, forcing divisibility of its normalized
Jones polynomial by $V(J)$. Exact Laurent-polynomial division fails for all
eight pairs. The move paths (14 moves total: 4 R1, 6 R2, 4 R3) and divisibility
checks were independently verified.

## Knot-type entries

For the four entries with both endpoint arcs in the exterior face, joining the
head to the leg there gives a zero-crossing shortcut, so these are knot-type
spherical knotoids. Their closures have connected alternating diagrams, and
the exhaustive projection-graph audit gives minimum edge cut 4 (in particular,
no two-edge cut). Purcell, Corollary 11.19, implies these are prime knots;
Turaev, Theorem 4.1, transfers primeness to their associated knot-type
spherical knotoids.

## Transfer to planar knotoids

These seeds have an exterior endpoint (the first endpoint for the tail cases,
the second for the head cases). Reverse the diagram if necessary so the tail
is the exterior endpoint. Normality is preserved by planar Reidemeister moves
(Turaev, Section 3.2). In an admissible planar product representing this
normal diagram, the product placement forces both factors to be tail-normal.
A planar-nontrivial normal factor remains spherical-nontrivial (Turaev,
Section 3.2), so such a planar factorization would induce a spherical
factorization, contrary to the spherical-prime certificates above.

## References

- V. Turaev, *Knotoids*, https://arxiv.org/pdf/1002.4133 (Sections 3.2 and
  4.3; Theorems 4.1 and 4.3).
- J. Purcell, *Hyperbolic Knot Theory*, Chapter 11,
  https://users.monash.edu/~jpurcell/book/11Alternating.pdf (Corollary 11.19).

The JSON file is an evidence index: it preserves each exact Gauss word,
crossing signs, exterior arcs, and the relevant certificate-file references.
