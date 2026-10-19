# Algebraic coloring invariance and the full involution comparisons

This note replaces reliance on coloring-search output with explicit affine
equations. No private argument or conclusion is used.

## Invariance of the two particular structures

The crossing maps, in incoming (under,over) order, are

    F1(x,y)=(x+1,1-x-y)                 over F3,
    F2(x,y)=(4x+3y,2y)                  over F5.

Negative crossings use their inverses:

    F1^-1(x,y)=(x-1,2-x-y),
    F2^-1(x,y)=(4x+4y,3y).

For both structures the region relation is simply r+s=a across a semiarc
of color a. It is independent of which side is read first. At an endpoint
it says 2r=a because the two sides are the same region.

### Identification with shadow biquandles

Use Oshiro's operations `a under* b = U(a,b)` and `a over* b = O(a,b)`:

| Structure | U(a,b) | O(a,b) | Region action r*a |
|---|---|---|---|
| W1 over F3 | a+1 | 1-a-b | a-r |
| W2 over F5 | 4a+3b | 2a | a-r |

Here F3 and F5 are the fields of integers modulo 3 and 5. These operations satisfy [Oshiro, Definitions 2.1–2.3](https://arxiv.org/html/1812.00801v1#S2.SS2), as follows.

The diagonal values U(a,a)=O(a,a) are a+1 and 2a. For fixed b, both operations are bijective in a: their coefficients are 1,-1 and 4,2, respectively, all nonzero in the respective fields. The switch S(a,b)=(O(b,a),U(a,b)) is the output-coordinate swap of F(a,b), hence bijective by the displayed inverses.

The three exchange identities in Definition 2.1 are

    U(U(a,b),U(c,b)) = U(U(a,c),O(b,c)),
    O(U(a,b),U(c,b)) = U(O(a,c),O(b,c)),
    O(O(a,b),O(c,b)) = O(O(a,c),U(b,c)).

Their respective common values are

| Structure | First identity | Second identity | Third identity |
|---|---|---|---|
| W1 | a+2 | 2-a-c | a+c-b-1 |
| W2 | a+b+2c | 3a+b | 4a |

The region action is involutive in r. The shadow compatibility identity

    (r*a)*(b over* a) = (r*b)*(a under* b)

has common value r+a-b+1 modulo 3 and r-a+2b modulo 5. Thus both structures are shadow biquandles. The region-coloring convention in Oshiro's Definition 3.2 is exactly s=r*a=a-r; since the action is involutive, reversing the transverse direction gives the same equation r+s=a.

### Planar-knotoid invariance

**Lemma.** For either structure, the number of colorings with each prescribed exterior, tail-region, and head-region color is invariant under oriented planar knotoid equivalence.

**Proof.** The standard local shadow-biquandle coloring correspondence across a Reidemeister move preserves all colors outside the move disk. Applying it with a fixed outside coloring also preserves identifications between boundary sectors belonging to the same global region. An allowed planar knotoid move has supporting disk disjoint from the endpoints and infinity, so this correspondence restricts to a bijection with the three region colors prescribed. Planar isotopy preserves the same coloring data. This proves the assertion.

The standard shadow-coloring result is [Oshiro, Proposition 3.3](https://arxiv.org/html/1812.00801v1#S3.SS2), stated there for connected link diagrams. The paragraph above supplies the local extension to planar knotoids with prescribed region colors; it is not a claim that Proposition 3.3 already states this exact knotoid invariant. [Gügümcü–Nelson, Theorem 1](https://arxiv.org/html/1803.11308v2#S4.SS1) gives the corresponding endpoint-preservation argument for biquandle semiarc colorings. The quandle-only end-specified construction is related precedent, not the theorem invoked for these biquandles.

At an endpoint the two sides of its semiarc are the same region, so its color is a=2r. Consequently the three-region count is equivalent to the recorded multiset

    (exterior color, tail-region color, first-arc color,
     head-region color, last-arc color).

The direct finite checks of all oriented local-move variants remain supporting verification; they are not needed in place of the above identification and lemma.

## Independent linear calculation from each source record

Let a0,...,a10 be semiarc colors and r0,...,r5 region colors. For each
crossing put the appropriate one of the four displayed affine crossing
maps into the two outgoing equations. For each arc impose r_left+r_right=a.
The faces are obtained directly from the signed Gauss word; the given
exterior arc set selects its region. These are affine linear equations
over F3 or F5, so ordinary modular Gaussian elimination gives their entire
solution space and its projection to the distinguished five-tuple.

affine_orbit_audit.py implements precisely these equations, independently
of the legacy coloring solver. Its JSON contains a point and projected
basis for each solution space, as well as tuple multiplicities. A zero
projected basis vector accounts for repeated tuples rather than being
discarded. Every reconstructed full solution is substituted into all
linear equations.

The transformations are rev: reverse the word and replace exterior arc
i by 10-i; mir: negate every visit and every crossing sign; sym: negate
the crossing signs only. These commuting involutions give all eight cases.
When reversing we retain the original crossing labels, so their attached
signs do not move. Relabelling crossings afterward would permute the signs
along with the labels; it would give the same diagram. This matches the
classification's conventions in §6.5 and its full-involution scope in §7.3
of [Goundaroulis–Dorier–Stasiak](https://arxiv.org/pdf/1902.07277v2).
The typo in the displayed example under 'Symmetry' in §6.5 is not used;
the operation is the stated reflection of the projection plane.
