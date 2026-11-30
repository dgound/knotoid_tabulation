# Spherical primeness from the endpoint-branched lift

These arguments add 41 and then 55 entries. The intermediate counts below are historical; [RESULTS.md](RESULTS.md) records the completed coverage.

## Construction and transfer theorem

For each normal endpoint reference, the recorded oriented planar Gauss diagram gives a diagram on $S^2$ with two marked endpoints. The audit traces its face rotation system and chooses a simple dual path between the endpoint regions. Cut along that path, follow the original interval on one sheet while toggling sheets at the crossed source arcs, then follow the reversed interval on the other sheet. The two traversals join at the branch points and give a closed knot diagram in the double cover of $S^2$ branched at the endpoints. The cover is $S^2$; regarding it as the standard sphere in $S^3$ gives the actual lifted knot.

The discovery code computes each lifted crossing sign by the `NONE`-parity rule in Knoto-ID's `DoubleBranchedCover.cpp`. The independent verifier reconstructs the lift from the branch path and the visit-direction formula

\[
\operatorname{sign}(c,\epsilon)=\operatorname{sign}(c)\,d_{\rm over}d_{\rm under},\qquad d=+1\text{ on the forward sheet traversal},\quad d=-1\text{ on the reversed traversal}.
\]

The two constructions agree for all 14 inputs; see [`lift_screen.json`](lift_screen.json) and [`verified_lift_proofs.json`](verified_lift_proofs.json). For the theta-curve correspondence, complete the projected knotoid arc $e_0$ by two closure arcs $e_+$ and $e_-$ whose union $\kappa=e_+\cup e_-$ is the unknotted constituent. Split $S^3$ into upper and lower balls along the projection sphere. The two closure arcs meet the sphere only at the branch endpoints, and each ball contains a boundary-parallel subarc of $\kappa$. The double cover of each ball branched along that trivial arc is a ball. Their common boundary is the double cover of the projection sphere branched at the endpoints, hence a sphere; gluing the two covering balls gives $S^3$. Consequently the closed diagram constructed above is exactly the preimage of $e_0$ in the Calcut–Metcalf-Burton branched cover, not a Jones-derived proxy. Their 2016 Main Theorem states that a theta-curve with an unknotted constituent is prime exactly when the lift of its remaining arc in the double cover branched over that constituent is a prime knot. [Calcut–Metcalf-Burton, *Double branched covers of theta-curves*](https://arxiv.org/abs/1509.07788)

## Seven certified lift references

Two lifts become prime alternating diagrams after explicit closed Reidemeister paths:

- **4_3:** target Gauss word `-1 2 -3 4 -2 1 -4 3`, signs `--++`; four moves.
- **5_6:** target Gauss word `-1 2 -3 4 -5 3 -2 1 -6 7 -4 5 -7 6`, signs `+++++++`; five moves.

Every move and its resulting diagram are recorded in [`lift_prime_search.json`](lift_prime_search.json). The path replay checks each R1, R2, and R3 move independently. Each target is cyclically alternating, has a connected crossing projection with no loop edge or edge cut of size one, two, or three, and has a planar cyclic rotation system with $V-E+F=2$. Hence each target is a connected prime alternating diagram; apply the reduced-alternating primeness theorem (for example Purcell, Corollary 11.19) to obtain a nontrivial prime knot. Calcut–Metcalf-Burton then gives the spherical prime conclusion.

Five raw lifts instead have all crossing signs equal, and their projection certificates are already connected and prime:

| Reference | Lift crossing signs | Direct normalized bracket |
| --- | --- | --- |
| 4_7 | `++++++++` | \(A^{12}+A^{20}-A^{32}\) |
| 5_18 | `----------` | \(-A^{-40}+A^{-24}+A^{-16}\) |
| 5_21 | `----------` | \(-A^{-44}+A^{-40}-A^{-36}+A^{-32}-A^{-28}+A^{-24}+A^{-12}\) |
| 5_22 | `----------` | \(-A^{-48}+A^{-44}-A^{-40}+A^{-36}-A^{-32}+A^{-24}+A^{-16}\) |
| 5_814 | `----------` | \(-A^{-44}+A^{-40}-A^{-36}+A^{-32}-A^{-28}+A^{-24}+A^{-12}\) |

Each bracket was computed directly from the lifted signed Gauss diagram and differs from the unknot bracket (1), proving the lift is nontrivial. The raw projection audit gives $V-E+F=2$, connectedness, no loop edges, and no separating edge set of size at most three for each. For the all-positive diagram of 4_7, apply Ozawa's Theorem 1.4 directly. For each all-negative diagram, mirror the diagram to make every crossing positive; connectedness, diagram primeness, and nontriviality are preserved. Ozawa's theorem then proves that each lifted knot is prime, and Calcut–Metcalf-Burton transfers this to spherical primeness. [Ozawa, *Closed incompressible surfaces in the complements of positive knots*, Theorem 1.4](https://www.komazawa-u.ac.jp/~w3c/research/pdf/positive.pdf)

## Bracket-convention diagnostic and planar transfer

The strict comparison of each direct lift bracket to the source catalogue's $P/v$ coefficient is exact for 4_3 and differs for the other 13 inputs. Separately, all 14 comparisons agree after the global substitution $A\mapsto A^{-1}$; this is recorded only as a convention/mirror diagnostic. It is not reported as an exact native Jones match, and no polynomial equality is used to infer primeness. The nontriviality checks above use the directly computed lift brackets themselves.

The bounded independent replay adds 41 planar-prime conclusions from these two new spherical prime references, bringing the verified coverage to 1,058 of 1,137. The two endpoint references 4_3 and 5_6 transfer by the project's normality argument. The other 39 use the already verified DBC product obstruction: their exact DBC is not divisible by the corresponding prime reference polynomial, under the admissible planar-product convention. The resulting names and remaining 79 cases are in [`verified_lift_proofs.json`](verified_lift_proofs.json). These additions are proof-overlay records; they do not alter the synced catalogue.

## Two further prime lifts from sharp Alexander genus

The independently verified positive/Alexander audit also handles lifts of `5_24` and `5_891`. For both, the Alexander polynomial is
\[
\Delta(t)=1-4t+6t^2-5t^3+6t^4-4t^5+t^6,
\]
which is irreducible modulo 2 and hence irreducible over \(\mathbb Z[t^{\pm1}]\). The certificate also gives a genus-3 Seifert surface, while \(\deg\Delta=6\); the bound \(\deg\Delta\le 2g\) makes the genus sharp. Genus additivity and Alexander-polynomial multiplicativity under connected sum (Burde–Zieschang, Propositions 7.4 and 8.14) imply that any factorization would force the factor with unit Alexander polynomial to have genus zero, hence to be the unknot. These lifts are therefore prime. The exact irreducibility, determinant, and genus certificates are recorded in [`verified_positive_alexander.json`](verified_positive_alexander.json). Their planar primeness transfer is under the same admissible-product convention stated above.
