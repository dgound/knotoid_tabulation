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

## Add a dataset

1. Add a schema-version-1 JSON file under `data/` with a top-level `records` array.
2. Add a descriptor to `data/manifest.json` with a unique `id`, `space` (`planar` or `spherical`), a descriptive `title`, the dataset path relative to `data/manifest.json`, optional coverage metadata, and its invariant keys and display labels.
3. Give every record a unique ID within its space, a valid classification status (`prime`, `candidate_prime`, `not_prime`, or `composite`), a `labelColor` (`black`, `red`, or `blue`), and a diagram path such as `assets/planar/5_7.svg`. Diagram paths are relative to the site root. Keep planar exterior-region arcs in `gauss.exterior`; the spherical view does not display that field.
4. Store invariant values as `{ "value": "…", "source": "…", "match": "…" }`. Use `"value": null` when a value is unavailable; the interface displays “Not available” and never substitutes zero.
5. Run the validator and preview both spaces. The viewer merges every manifest dataset for a space, derives crossing options from loaded records, and does not impose a crossing ceiling. Adding a dataset requires no application-code change.

The validator checks the manifest and dataset schemas, duplicate space/ID pairs, the four status values, colors, invariant keys and nullable values, Gauss visits and signs, planar exterior data, and the existence and location of SVG assets. The standard-library tests include a valid seven-crossing record to guard against hard-coded crossing ceilings.

## GitHub Pages

`.github/workflows/pages.yml` publishes `site/` only when manually dispatched. In the repository Pages settings, select GitHub Actions as the source, then run Publish Knotoid Atlas. The validation workflow checks catalogue changes on pushes and pull requests.

Deployment has not been activated. A private repository does not generally make its Pages website private; choose the intended audience before enabling publication. Private-repository Pages also requires an eligible GitHub plan.

## Current catalogue and provenance

The initial datasets contain 1,137 planar entries through five crossings and 156 spherical entries through six crossings. They omit the trivial diagram because it is not listed in the source catalogues. Planar values are the loop-arrow and double-branched-cover Jones polynomials; spherical values are the arrow polynomial. Values are preserved verbatim, including variable conventions.

The planar values were joined by the full Gauss code, crossing signs and exterior arcs to unique raw invariant rows. A partition identifier was not used as a substitute for a diagram-level match. Spherical identifiers and Gauss data were reconciled against the original catalogue and arrow-polynomial table. `data/provenance.json` records source hashes and methods; `assets/provenance.json` records original PDF and exported SVG hashes. The SVG files preserve the original published diagram geometry.

Statuses are transcribed from the named catalogues: 1,125 planar prime entries, 12 historical candidate entries, and 156 spherical prime entries. Later proofs have not been applied as an overlay. Matching polynomial values never establish equivalence. Red labels denote knot-type entries; blue labels denote spherical representatives in the planar catalogue. Neither color encodes classification status.

The checked-in JSON and SVG files suffice to run and extend the site. `tools/build_catalogue.py` and `tools/export_diagrams.py` are optional import utilities for source archives (the latter requires PyMuPDF); those archives are not required for viewing. Add future crossing ranges as separate datasets with distinct record IDs. No JavaScript change is needed.
