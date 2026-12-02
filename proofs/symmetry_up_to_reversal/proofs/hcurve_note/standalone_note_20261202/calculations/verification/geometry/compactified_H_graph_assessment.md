# Compactified H-graph and endpoint subgroup screen

## Geometric construction

Moltmaker and van der Veen, *New Quantum Invariants of Planar Knotoids*, §2.1, Definition 4 and Proposition 2, identify planar knotoids with label-preserving isotopy classes of simple H-curves in \(\mathbb R^2\times[-1,1]\). Their H-graph has two trivalent vertices joined by the knotoid edge; the two auxiliary lines pass through the respective vertices. They state that replacing the slab by \(\mathbb R^3\) and extending the auxiliary lines to infinite lines gives the equivalent rail-knotoid model ([published article](https://link.springer.com/article/10.1007/s00220-023-04738-1)).

The one-point compactification of that standard model has two labeled endpoint vertices (tail and head), one central edge, and four rail half-edges incident to a common point at infinity. Thus it is a spatial graph with two trivalent vertices and a marked four-valent infinity vertex. An ambient isotopy of \(\mathbb R^3\) extends over its one-point compactification fixing infinity. Consequently, the label-preserving spatial-graph isotopy class is a well-defined necessary invariant of the planar knotoid, provided one uses the standard H-curve/rail construction.

This does **not** justify choosing arbitrary planar shortcut paths from endpoints to an exterior point and declaring them equivalent. Such paths can wind around the diagram or form nontrivial auxiliary tangles. The paper's construction avoids this ambiguity by using the prescribed auxiliary lines and the simple-H-curve condition. If a shortcut implementation is proposed, it needs an explicit proof that its choices always give the same labeled graph.

## Finite-group endpoint test

For a labeled compactified graph \(\Gamma\), let \(G_\mathrm{tail}\) and \(G_\mathrm{head}\) be the images in \(\pi_1(S^3\setminus\Gamma)\) of the local peripheral groups at the two trivalent vertices. Each local group comes from the boundary of a small vertex ball punctured by the three incident edges (abstractly a rank-two free group); its image is defined up to conjugacy. For a finite group \(F\), every homomorphism \(\rho:\pi_1(S^3\setminus\Gamma)\to F\) yields the ordered pair
\[
(|\rho(G_\mathrm{tail})|,\;|\rho(G_\mathrm{head})|).
\]
The multiset (or count profile) of these pairs over all homomorphisms is invariant under label-preserving graph isotopy: the induced group isomorphism carries the two peripheral subgroups to conjugates, and precomposition bijects the homomorphism sets. This is therefore a sound *necessary* finite-group obstruction, once a graph-complement presentation and the peripheral subgroup maps are derived correctly.

Rotation that interchanges the top/bottom rail half-edges but fixes the two endpoint vertices leaves these vertex-subgroup orders in place, so this test cannot exclude rotation alone. For the pending comparison of a single diagram \(K\) with \(\operatorname{revrot}(K)\), the relevant necessary condition is that its ordered profile satisfy \(C_K(t,h)=C_K(h,t)\); asymmetry excludes that reversal-plus-rotation equivalence. This could retain information lost by the spherical theta-curve quotient.

## Limits and next step

This assessment establishes the construction and the validity conditions for the proposed test; it contains no computed group profiles and certifies no case. Equal profiles prove nothing. Before computation, the implementation should document the graph Wirtinger generators, the three meridians at each trivalent vertex, and the maps of the punctured-sphere peripheral groups into the global complement group. The marked infinity vertex and four rail branches must be preserved consistently in both source and transformed diagrams.

