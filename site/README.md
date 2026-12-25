# Knotoid Atlas

Knotoid Atlas is a static catalogue viewer. It reads a versioned JSON manifest and one or more planar or spherical datasets, then resolves each record's diagram path from the site root. It uses browser APIs and local files only; no package installation, framework, or CDN is required.

## Preview

From the repository root, start a local static server:

```sh
python3 -m http.server 8000 --directory site
```

Open <http://localhost:8000>. The server is needed because browsers block `fetch()` from local `file:` URLs. To validate the catalogue before previewing, run:

```sh
python3 tools/validate_catalogue.py
python3 -m unittest discover -s tools/tests
```

## Overview dashboard

`overview.html` is a second page over the same manifest and datasets. It shows headline counts, diagrams per crossing number stacked by status and by knot type, the writhe distribution, and groups of diagrams whose stored invariant strings are identical. Those groups are candidate groupings only; equal invariants do not establish equivalence and change no status. The page also lists every manifest dataset with its load state and renders `data/provenance.json`. It loads all datasets once, scopes to a crossing number from the filter row or by clicking a column, links each diagram back to the Atlas, and needs no application-code change when a dataset is added.

## Add a dataset

1. Add a schema-version-1 JSON file under `data/` with a top-level `records` array.
2. Add a descriptor to `data/manifest.json` with a unique `id`, `space` (`planar` or `spherical`), a descriptive `title`, the dataset path relative to `data/manifest.json`, optional coverage metadata, and its invariant keys and display labels.
3. Give every record a unique ID within its space, a valid classification status (`prime`, `candidate_prime`, `not_prime`, or `composite`), a `labelColor` (`black`, `red`, or `blue`), and a diagram path such as `assets/planar/5_7.svg`. Diagram paths are relative to the site root. Keep planar exterior-region arcs in `gauss.exterior`; the spherical view does not display that field.
4. Store invariant values as `{ "value": "…", "source": "…", "match": "…" }`. Use `"value": null` when a value is unavailable; the interface displays “Not available” and never substitutes zero.
5. Run the validator and preview both spaces. The viewer merges every manifest dataset for a space, derives crossing options from loaded records, and does not impose a crossing ceiling. Adding a dataset requires no application-code change.

The validator checks the manifest and dataset schemas, duplicate space/ID pairs, the four status values, colors, invariant keys and nullable values, Gauss visits and signs, planar exterior data, and the existence and location of SVG assets. The standard-library tests include a valid seven-crossing record to guard against hard-coded crossing ceilings.

## GitHub Pages

`.github/workflows/pages.yml` publishes `site/` only when manually dispatched. In the repository Pages settings, select GitHub Actions as the source, then run Publish Knotoid Atlas. The validation workflow checks catalogue changes on pushes and pull requests.

A private repository does not generally make its Pages website private; choose the intended audience before enabling publication. Private-repository Pages also requires an eligible GitHub plan.

## Current catalogue and provenance

The Atlas lists 7,522 prime planar knotoids and 156 prime spherical knotoids through six crossings, up to all involutions. It omits the trivial diagram. Open [the planar six-crossing catalogue](index.html#space=planar&crossings=6) to see the 6,385 new entries. A record can be linked directly, for example [6_3953](index.html#space=planar&crossings=6&id=6_3953).

Red labels denote knot-type knotoids. Blue labels identify the chosen planar representatives of proper spherical knotoids. The first 121 planar labels at six crossings agree with the spherical catalogue. The first three are red and the following 118 are blue. The other 6,264 labels are black.

Planar loop arrow and double-branched-cover Jones polynomials are matched by the exact Gauss word, crossing signs and outer-region arcs. Spherical entries carry their arrow polynomial. Equal values alone do not establish equivalence. The original 1,137 planar records through five crossings retain the 12 decisions in `data/resolved-pairs.json`. The six-crossing entries come from the [verification package](https://doi.org/10.5281/zenodo.25616435). The site uses no external service when displaying the data.

The source hashes are in `data/provenance.json`. For the original tables, `assets/provenance.json` records the source PDF and SVG hashes. For the six-crossing planar table, `assets/planar-six-provenance.json` records the extended Gauss code and SVG hashes. The plotter checks the crossing order, outer region and separation of nonincident segments before drawing the underpass gaps.

### Rebuild the six-crossing dataset

The checked-in JSON and SVG files suffice to view the catalogue. To rebuild the six-crossing data, run `bash reproduce.sh full` in the extracted verification package. This verifies the archive and generates `planar/evaluated.tsv` in the working directory reported by the script. Run the following from the repository root using Python 3.11 or later and a research checkout containing `tools.knotoid_plot` and its dependencies.

```sh
python3 tools/render_planar_catalogue.py /path/to/knotoid_verification/planar_six_crossings.tsv --research-root /path/to/knotoid_classification_code
python3 tools/import_planar_six.py --verification /path/to/knotoid_verification --evaluated /path/to/planar/evaluated.tsv
```

Then run the additional calculations below. The legacy importers `tools/build_catalogue.py` and `tools/export_diagrams.py` regenerate only the original catalogues. If rebuilding those from their source archives, do so before importing the six-crossing planar data.

## Additional invariants and math typesetting

KaTeX 0.16.22 is vendored locally (MIT license in `vendor/katex/LICENSE`). Only visible cards and opened details are typeset. Original values remain unchanged for search, copying and JSON export; every original and added formula is checked with `node tools/tests/test_math.cjs`. Additional fields deliberately do not change the manifest's original polynomial partition keys.

The catalogue adds W1/W2 full tuple multisets for planar records; the spherical index polynomial; ordered over/under closure normalized brackets; certified signed heights or explicit bounds; certified minimal sign sequences when available; and restricted S5/S6 raw counts for both displayed and reversed orientations. Both group computations completed in both orientations for all 6,254 distinct signed Gauss codes across the three datasets. See `invariants.html` for definitions and limitations. Spherical W1/W2 values are inapplicable without a planar exterior. For 2,033 records, including 1,746 of the six-crossing planar entries, the calculation does not certify a minimal sign sequence. The Atlas displays the available bounds and marks the sequence as unavailable.

To recompute using the separate research checkout:

```sh
python3 tools/knotoid_invariants_batch.py --research-root /path/to/knotoid_classification_code --site site --output /tmp/catalogue-results.json --groups
python3 tools/integrate_invariants.py --site site --results /tmp/catalogue-results.json
python3 tools/validate_catalogue.py
node tools/tests/test_math.cjs
```

The batch reads all manifest datasets. The integration checks exact signed Gauss codes and planar exterior data before joining. Calculator and input hashes are recorded in `data/additional-invariants-provenance.json`; the adapter depends on the documented research checkout and its calculator modules. No new mathematical separation or status promotion is inferred.
