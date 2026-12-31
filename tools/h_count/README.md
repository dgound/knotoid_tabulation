# H-count invariant for the planar catalogue

`h_count.tsv` lists, for each of the 7,522 planar records, the H-count invariant `I` and its eight terms `N_0` to `N_7`. The column order is identity, mirror, symmetry, rotation, reversion, mirror-reversion, symmetry-reversion, rotation-reversion. The definition is the one of the `H_curve_107` package and of the classification paper.

The 214 values of the 107 pairs agree with `results.tsv` of `H_curve_107` in every term.

## Recompute

The construction of the H-curve presentation is taken unchanged from the `H_curve_107` package (`verify.py` and its `src` folder). `count.cpp` is the counter of that package with one change: it also accepts a single free zero-edge generator, which occurs for 9,908 of the 60,176 images. A sample of 400 of these was recounted with the unchanged counter and two free generators, with the same result.

```sh
python3 -B tools/h_count/build_requests.py /path/to/H_curve_107 site/data /tmp/requests.jsonl 6
c++ -O3 -std=c++17 tools/h_count/count.cpp -o /tmp/h_count
python3 -B tools/h_count/run_counts.py /tmp/h_count /tmp/requests.jsonl /tmp/h_count.tsv 12
python3 tools/h_count/apply_to_site.py --site site --h-count tools/h_count/h_count.tsv
```

The first step takes about a minute and the counting about three minutes on twelve cores. `apply_to_site.py` also removes the W1/W2 signatures and the restricted S5/S6 counts and adds the writhe.
