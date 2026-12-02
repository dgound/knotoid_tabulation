# Compactified H-graph invariant (exploratory)

## Geometric model

Use the standard rail compactification: the central knotoid edge lies in a bounded-height slab, with a rail attached at each labeled endpoint and extended to infinity in both height directions. For the planar converter, choose disjoint planar endpoint-to-exterior lane paths on each of the upper and lower half-rays. At every finite height the two lane positions must be distinct; they may approach their common exterior point only asymptotically. Extend each resulting motion of two points in \(\operatorname{Conf}_2(\mathbb R^2)\) to plane homeomorphisms \(\phi_{s,z}\), continuously in isotopy parameter \(s\in[0,1]\) and height \(z\), with common bounded \(xy\)-support, \(\phi_{0,z}=id\), and \(\phi_{s,z}=id\) near the central edge. Then \((p,z)\mapsto(\phi_{s,z}(p),z)\) is a height-preserving proper ambient isotopy and extends over one-point compactification. Choose tame tails so infinity is a locally well-behaved four-valent vertex. Projected lane crossings with the central diagram do not affect this isotopy. The converter must still verify the original exterior choice and genus-zero rotation system; these checks do not replace the geometric lane conditions.

The pilot's counterclockwise vertex orders were corrected after the initial inference and are recorded in its rotation diagnostic: tail \((zero,plus\_tail,minus\_tail)\), head \((zero,minus\_head,plus\_head)\), and infinity \((plus\_tail,plus\_head,minus\_head,minus\_tail)\). This records diagnostic provenance, not an additional mathematical claim.

## Finite-group profile

For each homomorphism from the graph-complement group to a finite group \(G\), record the conjugacy classes of the five edge meridians and the ordered pair of orders of the images of the local peripheral subgroups at tail and head. The multiset of these records over all homomorphisms is invariant under labeled spatial-graph isotopy: the induced group isomorphism transports meridians and peripheral subgroups up to conjugacy, and precomposition bijects the homomorphisms.

For reversal-rotation, the five edge conjugacy classes ordered as \([zero,plus\_tail,plus\_head,minus\_tail,minus\_head]\) map to \([zero,minus\_head,minus\_tail,plus\_head,plus\_tail]\); the endpoint subgroup-order pair is swapped. In symmetric groups, inversion preserves cycle type, so reversing meridian orientations does not change these conjugacy-class entries. This note records the candidate invariant and convention only; it makes no case-level numerical or status claim.
