# Divisibility obstruction for admissible planar products

This is a mathematical obstruction under the project's admissible planar
product convention. It does not say that divisibility, or equality, proves a
product decomposition.

## Local product formula

Write $P_K(A,v)$ for the current normalized double-branched-cover invariant,
with $P_{\mathrm{trivial}}=v$. For an admissible product $AB$, the joining
identification joins the head of $A$ to the tail of $B$, and at least one of
those joining endpoints lies in the exterior face.

Suppose first that the tail of $B$ is exterior, so $B$ is tail-normal. Insert
$B$ near the head of $A$. By normality, choose a disk $D$ enclosing the
inserted diagram except for its short attaching tail segment. Its boundary
meets $AB$ once, on the connecting arc, and it contains the final head but not
the final tail. Use the double cover of the projection disk branched at the
two endpoints; this is the annular model of the covering solid torus. Since
$D$ contains exactly one branch point, its branched double cover $\widetilde
D$ is a disk (the standard covering model is $z\mapsto z^2$). The two preimages of the
attaching point are the two points where $\partial\widetilde D$ meets the
lifted knot. The two lifted copies of the inserted arc join at the
ramification point over the head. Thickening $\widetilde D$ slightly,
including the lifted crossing heights, gives a ball $H$ containing a single
properly embedded arc, with boundary sphere meeting the lifted knot exactly
twice.

Replace the arc in $H$ by a trivial, boundary-parallel arc with the same
endpoints, chosen as the lift of a simple terminal arc downstairs. The
replacement leaves the outside fixed and, downstairs, gives $A$ up to planar
isotopy. The branch endpoints remain fixed: the head stays at its coordinate,
and the simple arc merely prolongs $A$. Thus the replacement upstairs is
$\operatorname{lift}(A)$. Capping the removed arc by a trivial arc in a second
ball defines a knot $J_B$ in $S^3$; this construction uses only the inserted
$B$, not the host $A$. Hence the local connected sum is inside the covering
solid torus and

$$\operatorname{lift}(AB)=\operatorname{lift}(A)\#J_B.$$

Making the same insertion into the trivial knotoid gives
$$\operatorname{lift}(B)=\text{annular core}\#J_B.$$
Let $V$ be the normalized ordinary knot bracket, with $V(\text{unknot})=1$.
The standard normalized-bracket state-sum rule for local connected sum
therefore gives

$$P_{AB}=P_A V(J_B),\qquad P_B=vV(J_B),\qquad vP_{AB}=P_AP_B.$$

If instead the head of $A$ is exterior, reverse the product placement. Reversal
does not change the associated unoriented covering knot, so the same formula
follows. This local branched-cover and bracket argument explains the identity;
the finite product checks below are implementation evidence only.

## Prime-spherical divisibility test

Let $S$ be the spherical image of a planar knotoid $K$ (which need not itself
be normal), and suppose $S$ is prime. In an admissible planar decomposition
of $K$, at least one factor is normal or reverse-normal. If the factors are
planar-nontrivial, Turaev's normality result implies that this factor is
spherical-nontrivial. Spherical primeness then forces its spherical type to
be $S$ (up to reversal for the head case), while the other factor has
spherical type the unit. Turaev's normal uniqueness identifies the polynomial
of this normal factor with $P_{\mathrm{normal}(S)}$; reversal leaves its
unoriented covering knot unchanged.

Thus the normalized factor
$$Q_S=P_{\mathrm{normal}(S)}/v$$
is a necessary factor of $P_K$ in $\mathbb{Z}[A^{\pm1},v]$. Therefore, if exact
division fails even over $\mathbb{Q}[A^{\pm1},v]$, no such admissible planar
decomposition exists. This test has no factor-crossing bound. Divisibility
alone does not establish a decomposition.

The argument uses the specified admissible product convention; it makes no
claim about other possible definitions of planar product.

## Evidence and references

The finite 39,056 product checks and their independent replay support the
implementation of the product identity; they are not the proof of it. The
saved loop-arrow fixture records that ordinary loop-arrow multiplication
fails, so that invariant is not used for this obstruction.

- V. Turaev, *Knotoids*, https://arxiv.org/pdf/1002.4133 (normality and normal
  uniqueness in Section 3.2; products in Section 4.1; primeness in Section 4.2).
- A. Barbensi, D. Buck, H. A. Harrington, and M. Lackenby, [*Double branched
  covers of knotoids*](https://people.maths.ox.ac.uk/lackenby/knotoidsNEW.pdf),
  Section 3.2, for the global double-cover construction used here.
- The normalized bracket local connected-sum rule follows by applying the
  usual bracket state sum to the tangle diagram with a local knot inserted:
  states in the two disjoint regions are independent, and the normalization
  factors multiply.

The independently verified finite-data scope and counts are recorded in
[`RESULTS.md`](RESULTS.md).
