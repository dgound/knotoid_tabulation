# Historical provenance audit: 5_99

Read-only audit of the archived Python classifier and historical files. No classifier/search was run and no manuscript/repository files were edited. This records the observed code path and limits; it is not a new proof of isotopy.

## Relevant code semantics

Archived Python 2 source: `/Users/dimos/Documents/GitHub/knotoid_classification_code/deprecated/classifier/gen_final.py`.

- `mir_sym(gc)` at lines 2323–2328 negates every visit in `gc[0]` and leaves `gc[1]` (crossing signs) and `gc[2]` (exterior-region arcs) unchanged. This is the historical rotation/mirror-symmetric involution used here.
- In the `--involution` pass, lines 2831–2838 merge the two invariant columns into the key `p = line[3] + '|' + line[4]`, while retaining the full three-field code string separately.
- Lines 2853–2871 group rows by that invariant key and build `map_gc_to_partitions` from each exact full code string to its invariant key. Lines 2894–2900 transform one representative code from each invariant-key group by `mir_sym`, serialize the full code, and look up the resulting exact code string to set `mir_sym_partition[p]`.

Therefore this path is an exact transformed-code lookup into rows grouped by an invariant pair. The grouping key is not an R-move-connected component, and this mapping alone does not establish isotopy or a Reidemeister certificate. The source inspected does not itself emit the text `original=mirror_symmetric` or `rotatable`.

## 5_99 data check

Historical record: `/Users/dimos/switchdrive/research/current research/classification/old_versions/Invariants_statistics/output_list5_mirror_symmetric_final.txt`, lines 287189–287190.

The source code is `-1 -2 2 3 -4 1 -5 4 -3 5 | --++- | 2`. Applying the archived `mir_sym` gives `1 2 -2 -3 4 -1 5 -4 3 -5 | --++- | 2`, which is exactly the preceding row. The two rows have identical loop-arrow and branch-cover polynomial columns. The transformed row is marked `not_prime, NA, NA`; the source row is marked `prime, PID:296, original=mirror_symmetric`.

The historical table `/Users/dimos/switchdrive/research/current research/classification/old_versions/final lists/rotatable_plane.txt` contains `5_99` at line 60 (and `5_100` at line 61). The corresponding historical primes table `/Users/dimos/switchdrive/research/current research/classification/old_versions/Invariants_statistics/primes_5_crossings_plane.txt` has header `gc1 gc2 gc3 status name is.knottype is.knotoid.on.the.sphere isotopy.class` and uses `original=mirror_symmetric` for the 5_99 row.

## Conclusion and limits

The user’s recollection is consistent with the observed data: the transformed Gauss code for 5_99 occurs literally in the old data, with the same two invariant values, and the Python involution routine performs exact full-code lookups. But this audit did not locate the writer/decision step that attached the historical isotopy label; the archived Python files inspected contain no literal label writer. In particular, the invariant-key mapping is not itself proof that the two codes are isotopic. The precise historical labeling procedure remains unverified until the external report-generation step or its inputs are found.

## Additional report-writer lookup (2026-12-01)

Inspected `/Users/dimos/switchdrive/research/current research/classification/old_versions/Invariants_statistics/` without loading its large data files. Its inventory is `stats.R` (4.2 KB), `README` (4.3 KB), `primes_5_crossings_plane.txt` (77 KB), `only_branch_5.txt` (67 MB), and `output_list5_mirror_symmetric_final.txt` (103 MB); there are no hidden files or `.Rhistory`. `stats.R` reads the 7-column `output_list5_mirror_symmetric_final.txt` and computes invariant statistics. It contains no label-generation logic. No `.Rmd`, `.ipynb`, or `.sage` files are present in that folder.

Under archived `old_versions`, the only Sage files are `figures/plane/tmp.sage` and `figures/sphere/tmp.sage`; targeted searches for `isotopy.class`, `original=mirror_symmetric`, `rotatable`, and `map_gc_to_partitions` found no label writer there. The archived classifier source and its notebooks/R/Sage files also yielded no such writer. The exact source step that assigned `original=mirror_symmetric`, and the originating input/report script, remain unknown from the searched material.

Clarification: the fact that the transformed code occurs as another row is not a self-code match. A self-code match would require equality with the original (or an allowed reversal variant); alternatively, a transformed image could be matched to a representative already proved connected by valid moves. The historical rows and classifier lookup inspected here do not supply that connection certificate. Thus the user's equality-rule recollection is a sufficient criterion only with one of those same-class conditions, not mere occurrence somewhere in the dataset.
