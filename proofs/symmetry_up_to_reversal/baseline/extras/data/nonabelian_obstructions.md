# Extended homotopy-index rotation screen

## Result

The exact rational-ray computation in `extended_homotopy_results.json` gives four rotation obstructions among the six remaining planar diagrams:

| Diagram | Normalized \(\widetilde H_o=\widetilde H_u\) | Under \(\psi(x)=x^{-1},\;\psi(y)=y^{-1}\) | Result |
|---|---|---|---|
| `5_487` | \(2-y^{-1}x^{-1}-xy\) | \(2-yx-x^{-1}y^{-1}\) | Different; rotation obstructed |
| `5_562` | \(2-yx-x^{-1}y^{-1}\) | \(2-y^{-1}x^{-1}-xy\) | Different; rotation obstructed |
| `5_875` | \(2-y^{-1}x^{-1}-xy\) | \(2-yx-x^{-1}y^{-1}\) | Different; rotation obstructed |
| `5_945` | \(2-y^{-1}x^{-1}-xy\) | \(2-yx-x^{-1}y^{-1}\) | Different; rotation obstructed |
| `5_542` | \(0\) | \(0\) | No decision |
| `5_575` | \(0\) | \(0\) | No decision |

The words are elements of the free group \(F(x,y)\), so the unequal displayed words are distinct. The ordinary homotopy-index polynomials agree with the rotation transform on all six; the distinction for the four cases appears only after retaining the full words in the extended invariant.

## Evidence and scope

The computation used optimal orthogonal layouts from the historical plotting model and exact rational cuts. It tested 12 parallel ray directions spanning all four quadrants; each ray through a bend/crossing vertex was rejected. The normalized extended polynomials agree across all valid directions (6–10 per diagram). Their abelianizations match the independent planar face-potential calculation crossing by crossing. Four knot-type controls (`3_1`, `4_1`, `5_1`, `5_2`) have zero extended polynomials. Five strict R1/R2/R3 fixtures preserve the normalized extended polynomial at both endpoints.

The result is an invariant obstruction, not an equivalence proof when the values agree. In particular, `5_542` and `5_575` remain undecided by this test.

The primary reference is Igor Nikonov, “Homotopy index polynomials for knotoids,” arXiv:2607.04737v1, especially §§2.4–2.7 and 3 (Definitions 3 and 7, Propositions 4 and 7). The data, code, and hashes are pinned in `extended_homotopy_results.json`.
