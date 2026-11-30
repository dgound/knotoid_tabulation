# Bridge-number obstruction for five lifted knots

## Scope and proof status

The exact closed lift diagrams under consideration are `5_7`, `5_14`, `5_16`, `5_17`, and `5_421`. The discovery data and successful three-seed coloring sequences are in [`wirtinger_bridge_screen.json`](wirtinger_bridge_screen.json); it records five diagrams with a Wirtinger-number upper bound of at most 3. The independent verifier passed: these five exact lifts are prime, and 19 further catalogue entries transfer by the existing verified DBC nondivisibility criterion. The exact source codes, reconstructed lifts, coloring sequences, factor exclusions, and transfer references are recorded in [`verified_bridge_primality.json`](verified_bridge_primality.json). The lift identities are tied to exact diagram codes, not polynomial matches.

## From a coloring sequence to a two-bridge factor problem

A successful coloring sequence starting from three seed arcs is a 3-seed Wirtinger generating sequence for the displayed knot diagram. Blair, Kjuchukova, Velazquez, and Villanueva, Definition 1.2 and Theorem 1.3, identify the minimum Wirtinger number with bridge number; hence each displayed lift $K$ satisfies $b(K)\leq 3$. [BKVV, *Wirtinger systems of generators of knot groups*](https://arxiv.org/abs/1705.03108)

Suppose such a lift is composite. Schubert's bridge-number formula gives

$$
b(K_1\#K_2)=b(K_1)+b(K_2)-1.
$$

Every nontrivial knot has bridge number at least 2, so a composite knot has bridge number at least 3. Three nontrivial factors would have bridge number at least 4. Therefore $b(K)=3$ and $K$ has exactly two nontrivial factors, each with bridge number 2. Such factors are precisely two-bridge knots. [Burde–Zieschang, *Knots*, Theorem 7.9](https://webhomes.maths.ed.ac.uk/~v1ranick/papers/burdzies.pdf)

For a two-bridge knot $b(p,q)$, the determinant is $p$; $p=1$ is the unknot, so nontrivial factors have $p>1$. Determinant is multiplicative under connected sum. Thus the only possible determinant splittings are:

| Lift determinant | Two-bridge factor determinants |
| ---: | --- |
| 9 | 3 × 3 |
| 35 | 5 × 7 |
| 21 | 3 × 7 |
| 49 | 7 × 7 |

The coefficient lists below are ordered by ascending powers and Alexander polynomials are understood up to the unit $\pm t^k$. The exhaustive two-bridge lists in these determinant classes follow from Schubert normal forms, equivalently by checking odd, coprime $q$ with $0<q<p$ up to mirror in the Minkus formula

$$
\Delta_{b(p,q)}(t)\doteq\sum_{k=0}^{p-1}(-1)^k t^{\,\sum_{i=1}^{k}(-1)^{\lfloor iq/p\rfloor}}.
$$

Hoste's paper uses a convention that swaps the usual $p,q$ roles, so that convention must be accounted for when enumerating. [Hoste, *A Note on Alexander Polynomials of 2-Bridge Links*, Theorem 1](https://arxiv.org/abs/1907.03812)

- determinant 3: `[1, -1, 1]`;
- determinant 5: `[1, -1, 1, -1, 1]` or `[1, -3, 1]`;
- determinant 7: `[1, -1, 1, -1, 1, -1, 1]` or `[2, -3, 2]`.

The target lift data are:

| Lift | Determinant | Alexander polynomial coefficients |
| --- | ---: | --- |
| 5_7 | 9 | `[1, -2, 3, -2, 1]` |
| 5_14 | 35 | `[1, -5, 8, -7, 8, -5, 1]` |
| 5_16 | 21 | `[1, -3, 4, -5, 4, -3, 1]` |
| 5_17 | 49 | `[1, -6, 11, -13, 11, -6, 1]` |
| 5_421 | 9 | `[1, -2, 3, -2, 1]` |

The three targets with determinants 35, 21, and 49 have monic Alexander polynomials of degree 6. The finite product degree/leading-coefficient check excludes these non-9 determinant cases by hand:

- determinant 35: factor degrees are 4 or 2 for determinant 5, and 6 or 2 for determinant 7. Product degrees are 10 (monic), 6 (leading coefficient 2), 8 (monic), or 4 (leading coefficient 2); none is degree 6 and monic.
- determinant 21: degrees are 2 for determinant 3 and 6 or 2 for determinant 7. Product degrees are 8 (monic) or 4 (leading coefficient 2), so none is degree 6.
- determinant 49: degrees are 6 or 2 for each determinant 7 factor. Product degrees are 12 (monic), 8 (leading coefficient 2), or 4 (leading coefficient 4), so none is degree 6 and monic.

For determinant 9, the target Alexander polynomial equals the trefoil Alexander polynomial squared. The only two-bridge determinant-3 knots are the trefoil and its mirror, so Alexander data alone do not exclude a composite lift. The exact Jones checks must compare each determinant-9 target against the trefoil-square, mirror-trefoil-square, and mixed trefoil/mirror products. The independently verified normalized Jones data are
\[
J_{3_1}(A)=A^4+A^{12}-A^{16},\qquad
J_{\overline{3_1}}(A)=-A^{-16}+A^{-12}+A^{-4},
\]
and for the lifts of both determinant-9 targets,
\[
J_{K_{5_7}}(A)=J_{K_{5_{421}}}(A)=-A^{-20}+A^{-16}-A^{-12}+2A^{-8}-A^{-4}+2-A^4.
\]
The three possible products have exponent intervals $[8,32]$, $[-32,-8]$, and $[-12,12]$ (trefoil-square, mirror-square, and mixed, respectively), all different from the target interval $[-20,4]$. Hence the Jones comparisons exclude all three possible trefoil connected sums for each target. The saved verifier confirms each exact product mismatch.

Bridge number at most 3 is not itself a primeness certificate: a connected sum of two two-bridge knots also has bridge number 3. The verified Alexander/Jones factor exclusions are essential to the argument.

The five direct prime lifts are `5_7`, `5_14`, `5_16`, `5_17`, and `5_421`. Nineteen further planar entries use the independently verified nondivisibility transfer: `5_419`, `5_420`, `5_422`, `5_423`, `5_427`, `5_824` connect to `5_7`; `5_601`–`5_604`, `5_766`, `5_767` to `5_14`; `5_714`–`5_717` to `5_16`; and `5_720`–`5_722` to `5_17`. This closes the 24 cases in the bridge stage.
