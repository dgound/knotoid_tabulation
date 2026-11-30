# Completed finite permutation proofs

The finite arguments for 5_21 / 5_814 and 5_24 / 5_891 have been checked independently from the earlier solvers. The mathematical statements and tables are in Sections 4–5 and Appendix A of `../research_note/technical_details.tex`.

## Exact conclusions

- For 5_21, with zero-edge meridian a single 3-cycle and upper-edge meridian of type (3)(2), there is one normalized homomorphism to S6 with endpoint subgroup orders (18,24). The reversed presentation has none. The twelve representatives exhaust the mixed 3-cycles; the other four 3-cycles cannot give head order24 by Lagrange's theorem.
- For 5_24, the homomorphisms to S5 with endpoint subgroup orders (4,20), modulo simultaneous conjugation, number one originally and three in reverse. The cyclic-order-four and fixed-point normalizations exhaust precisely fifteen cases per orientation.
- Every successful assignment is checked against all eleven original relations. The supplement lists all twelve generator images. The order20 groups have explicit generators p,h of orders5,4 with h p h^-1 = p^2 or p^3; their twenty normal forms p^r h^s are distinct.

## Why the reductions prove statements about the original groups

`diagram_audit.py` starts from the two original five-crossing words, signs and shortcut arcs. It reconstructs both theta words and all original/reversed crossing and vertex relations. Reversing every edge is checked by the explicit meridian-inversion map, which swaps the two endpoint subgroups. Comparison to the saved theta data is an additional check.

`reduction_audit.py` substitutes explicit words in a,b,u into every original relator. In each of the four presentations nine relators freely cancel, and exactly two remain. The retained generators are recovered literally, so these are equivalent presentations over arbitrary groups, not just necessary conditions in a finite group.

`s6_independent_audit.py` and `s5_independent_audit.py` implement their own permutation arithmetic without importing the earlier solvers. `crosscheck.py` separately evaluates the free-group reconstruction against their outputs: 54 normalized assignments, 648 images and 594 relator evaluations. Rejected rows have nonidentity residuals; successful rows have identity residuals.

The geometric implication is the subgroup-order lemma in Section4 of the paper: isotopy carries the two small punctured vertex spheres to their counterparts, so it preserves the conjugacy classes of the associated subgroup images. A vertex exchange would give a bijection of the counted homomorphisms. [Turaev, Section6.1](https://ir.library.osaka-u.ac.jp/repo/ouka/all/10080/ojm49_01_195.pdf) supplies the spherical-knotoid-to-labelled-theta construction; [Fleming–Mellor, Section3.2 and Figure12](https://da.lib.kobe-u.ac.jp/da/kernel/E0034449/E0034449.pdf) gives the diagram presentation convention. Reversal exchanges vertices while preserving the three edge labels.

Thus the asymmetries prove spherical non-reversibility. A planar equivalence to the reversed partner would imply spherical reversibility. Together with the previously established coloring exclusions for the other seven transformations, both planar pairs are inequivalent under all permitted involutions.

## Reproduce

Use Python3 without `-O`, from this directory:

```sh
python3 diagram_audit.py
python3 reduction_audit.py
python3 s6_independent_audit.py
python3 s5_independent_audit.py
python3 crosscheck.py
```

Only the standard library is required. `diagram_audit.py` also reads `../theta_diagrams.json`, included in the source bundle. JSON outputs retain full exact evidence. The checks are ordinary executable mathematical checks, not proof-assistant formalizations.
