# Unified theta-group proof — 2026-11-27

The current manuscript uses the same peripheral-subgroup representation argument for all four independent spherical non-reversibility obstructions. The earlier signed-height, height-one-tangle and closure knot-type arguments are consolidated into one short closing remark; the expanded closure-polynomial calculation is preserved in the verification-only details file. The two published Moltmaker–van der Veen separations are unchanged.

| Planar pair | Target | Tail/head image orders | Classes: original/reversed |
|---|---|---|---|
| 5_7 / 5_421 | S6 | (18,24) | 0 / 1 |
| 5_19 / 5_796 | S5 | (4,20) | 2 / 3 |
| 5_21 / 5_814 | S6 | (18,24) | 1 / 0 |
| 5_24 / 5_891 | S5 | (4,20) | 1 / 3 |

Counts are simultaneous-conjugacy classes, not raw homomorphism counts. For S6, the obstruction uses the invariant subset with zero-edge meridians single 3-cycles and plus-edge meridians of type (3,2,1); existence versus nonexistence in this subset suffices. For S5, only the vertex orders are imposed; the cyclic tail and nontrivial incident meridians follow from those orders. Reversal interchanges the peripheral vertex subgroups and preserves the three geometric edge labels.

The shared normalizations leave 12 substitutions for S6 and 15 for S5, for each orientation. A.3 states the vertex-exchange obstruction, the selected S6 cycle-type subset versus the order-only S5 count, and the results. A.3.1 gives common conventions, the universal reversal rule (reverse each edge list and invert every generator), and the shared finite-list reduction. The audit independently verifies the induced orientation isomorphisms and vertex-subgroup exchange. The appendix groups the four case calculations under S6 and S5, and names the examples by their explicit planar pairs. The comment markers and verification artifact retain D7/D19/D21/D24 as internal audit identifiers; the checker confirms each case heading’s pair before normalizing those labels for comparison. A.3.1 gives the common twelve-meridian numbering and vertex relations; each case retains its theta word and both reconstruction displays and reduced systems. The S6 two-row table lists the successful cases. The S5 section retains the separate theta words, reconstruction displays and residual systems, then combines the successful head data in a nine-row table with columns for pair, orientation, (i,j), u and h. The documented identities derive p and m for each row; the checker compares the full derived tuples against the archived head rows and checks permutation and subgroup orders. The eight full crossing-relation systems and exhaustive yes/no arrays remain in [the verification artifact](tmp/independent_equivalence/unified_theta_proof/verification/full_presentations.tex), byte-identical to the exact pre-edit A.4–A.7 source, including source data, both orientations and original tables; its header records source path and SHA-256. Expanded reversal maps, the former S5 table, the three original remarks and the explicit closure-polynomial calculation are preserved in [editorial details](tmp/independent_equivalence/unified_theta_proof/verification/editorial_details_20261129.tex). The affine shadow counts are invariants of oriented planar knotoids, not asserted to be invariant under the classification involutions. All eight transformed diagrams are compared separately: colorings leave only reversal, plus mirror-reversal for 5_19. Theta counts handle reversal for the four independent pairs, and mirror-invariance of the unrestricted S5 count also handles mirror-reversal for 5_19; the cited published theorem handles the other two. Reflection fixes the vertices and swaps the plus/minus edges, inducing a bijection of representation classes with the same ordered vertex-image orders. Thus the counts for D19, its reverse, and its mirror-reverse are 2, 3 and 3.

The planar coloring exclusions remain necessary; the closure knot-type argument for 5_19 in the closing remark is an alternative and is not required by the unified theta-group proof. Spherical non-reversibility alone does not distinguish arbitrary exterior-region choices.

## Files and reproduction

The main-text theorem now states completeness of the planar classification through five crossings, with a succinct proof following the six-pair reduction. `main_theorem.tex` is its synchronized excerpt; it is not a standalone document. The original enumeration and identifications are cited as part of that completeness proof, not newly recomputed.

`proofs_calculations.tex` is the synchronized source of the single calculations appendix, included by `knotoid_class.tex`. It presents the coloring counts as specializations of the standard shadow biquandle construction over F3 and F5, with prescribed region colors and a short cited invariance argument, followed by coloring calculations and theta-group normalization. The grouped S6/S5 sections retain the case-specific theta edge words, reduced systems, reconstruction formulas, successful-case tables and subgroup checks; A.3.1 gives the common twelve-meridian numbering and vertex relations once. The full crossing lists and exhaustive yes/no arrays remain in the current verification artifact `tmp/independent_equivalence/unified_theta_proof/verification/full_presentations.tex`, not manuscript input. The former standalone coloring lemma is removed; the calculations are unchanged. The D19 coloring calculation is an `example` environment, and the eight-count tuple, transformation order and fixed region-color convention are defined before the table. Source Gauss codes are in the main six-pair table, with shortcut/theta data in the appendix. The prior two-appendix layout is preserved in `tmp/independent_equivalence/unified_theta_proof/before_appendix_merge_20261127/`. The theorem statement is unchanged. Appendix A.1 separates Oshiro’s under/over operations from the positive crossing map: for p=5, the operations are U(a,b)=4a+4b and O(a,b)=3a, and their literal crossing rule gives the displayed map (4x+3y,2y). This corrects the operation-to-crossing identification; the coloring counts and later appendix calculations are unchanged.

From this directory run Python 3 without `-O`:

```
python3 audit_new_pairs.py
python3 head_certificates.py
python3 check_manuscript.py
```

Only the standard library is needed. The scripts regenerate adjacent JSON files.

- `source_geometry.py` independently reconstructs faces, shortcut insertions and Wirtinger relations, using the previously independently audited geometric convention; it does not import the general theta solver.
- `audit_new_pairs.py` verifies the two new reductions in the free group, checks every conjugacy-class choice (including discarded block/fixed-point cases), checks every original relation, and reproduces the 12/15-row tables. It verifies the explicit inverse-meridian isomorphism between orientations and its exchange of vertex subgroups.
- `head_certificates.py` verifies all five S5 successful cases using a 5-cycle p and an order-four h, the identity h p h^-1 = p^m, and twenty distinct normal forms p^r h^s. The S6 successful reversed case has u=(246), h=(346), and head image C2 x A4, of order24.
- `check_manuscript.py` independently compares the archived eight crossing systems and all sixteen vertex relators (four per diagram) with source-to-theta reconstruction. For each comment-marked current case, it compares the theta edge word, two reconstruction displays, two residual systems and remaining assignments with the archive after the specified shared-data moves. It checks the shared twelve-meridian numbering and four vertex relations against all three archived presentations that use them, and checks the explicit S6 normalization remains in the S6 section. The current two-row S6 and nine-row S5 tables are compared with archived exhaustive success sets and head data; each S5 row derives p and m and checks the permutation identities, orders and subgroup order. The four-row summary count table is checked against the retained success tables and archived exhaustive positives. The archived D7/D19 exhaustive tables are independently checked against JSON. The checker preserves and verifies the reconstruction formulas; it does not independently derive them.
- JSON retains every normalized row, reconstructed generator image, residual and order check. Raw counts for the new pairs are 0/720 and 240/360; they are secondary checks, not the numbers used in the manuscript table.

The existing two calculations were rerun separately from `../independent_final_audit/`:

```
python3 diagram_audit.py
python3 reduction_audit.py
python3 s6_independent_audit.py
python3 s5_independent_audit.py
python3 crosscheck.py
```

They reproduce classes 1/0 and 1/3, with all 54 assignments, 648 reconstructed images and 594 original-relator evaluations passing. The new source conversions also match the independently extracted general-solver presentations exactly. Extractor drafts containing transcription errors were corrected during review; they are not part of this proof package.

## Manuscript and scope

The reviewed November 29 manuscript build is 47 pages (Appendix A, pp. 24–31; Appendix B begins on p. 32); the captured Tectonic output is `manuscript_build.log`. No overfull boxes or undefined references were reported.

Canonical manuscript directory on the current machine:
`/Users/dimos/switchdrive/research/current research/classification/arxiv/`.
Compile `knotoid_class.tex` there with Tectonic. A dated backup beside the manuscript preserves the prior appendices and PDF. The mathematical proof uses Turaev's spherical-knotoid-to-labelled-theta construction and the standard spatial-graph Wirtinger presentation (Fleming–Mellor); all public references remain in the manuscript bibliography.

The current changes concern four pair proofs only. They do not independently reprove classification enumeration, minimality or primeness; do not modify the authoritative catalog; and do not alter any classifier run. The older research-note PDFs retain the earlier proof organization until separately revised. No private argument or conclusion is used. These are exact finite checks supporting a written proof, not proof-assistant formalization.
