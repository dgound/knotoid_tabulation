# A systematic classification of knotoids on the plane and on the sphere

Dimos Goundaroulis, Julien Dorier and Andrzej Stasiak

[Knotoid Atlas](https://dgound.github.io/knotoid_tabulation/) · [Verification package and catalogues on Zenodo](https://doi.org/10.5281/zenodo.25616435) · [Running the classifier](REPRODUCTION.md)

This repository contains the Rust generator and classifier used to tabulate
prime knotoids with at most six crossings, up to all involutions. Appendices B
and C of the manuscript give the complete planar and spherical tabulations,
respectively. The catalogue numbers in the Atlas and on Zenodo agree with
those in the manuscript.

| Crossings | 1 | 2 | 3 | 4 | 5 | 6 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Plane | 1 | 6 | 26 | 154 | 950 | 6,385 | **7,522** |
| Sphere | 0 | 1 | 2 | 8 | 24 | 121 | **156** |

At each crossing number the first planar entries correspond to the spherical
knotoids with the same catalogue numbers. For example, omitting the outer
region from the extended oriented Gauss codes of the first 121 six-crossing
planar entries gives the corresponding spherical codes.

## How the classification works

We consider all crossing numbers together. In the plane we use the loop
arrow polynomial and the normalized bracket of the covering knot in the solid
torus. On the sphere we use the arrow polynomial. We take into account
reversion, mirror reflection, symmetry and their compositions, including
rotation. Within each invariant class we look for sequences of
Reidemeister moves and involutions connecting the diagrams. In the plane
we keep track of the outer region throughout.

The arrow polynomial distinguishes all 156 spherical representatives up to
involutions. In the plane the two polynomials distinguish 7,308 representatives
and leave 107 pairs, six with five crossings and 101 with six. The two
members of each pair have the same spherical image up to involutions. The
H-curve invariant of Section 5 distinguishes all 107 pairs by counting
homomorphisms of the group of the complement of the H-curve into $S_6$.
Sections 6 and 7 establish primeness and determine the symmetries up to
reversion.

## Verify the manuscript

The Zenodo deposit (DOI [10.5281/zenodo.25616435](https://doi.org/10.5281/zenodo.25616435))
contains `knotoid_verification.zip`, `planar_knotoids.tsv` and
`spherical_knotoids.tsv`. The ZIP includes the programs, move certificates
and proof data for both surfaces. The two tables give the oriented Gauss
codes, the outer region in the planar case, and the symmetry results.

Unpack the ZIP and run one of the following commands **inside the extracted
`knotoid_verification` directory** on macOS or Linux.

| Command | Scope |
| --- | --- |
| `bash reproduce.sh verify` | Compare the independent enumerations, replay the connections, check the polynomial classes, H-curve counts, decompositions, primeness and symmetries, and regenerate both tables. |
| `bash reproduce.sh full` | Also generate all 16,568,416 planar and 2,388,060 spherical diagrams, evaluate their polynomials, prepare the inputs and replay the initial reductions. |
| `python3.11 -B export_catalogues.py --check ..` | Check the two downloaded TSV files in the parent directory using only the Python standard library. |

The two Bash commands replay the recorded moves. There is no need to
repeat the random searches that found them. Use CPython 3.11, a C++17
compiler and Rust with Cargo. See the archive README for the remaining
build requirements and offline options. Full verification uses
[Knoto-ID 1.4.0](https://github.com/dgound/Knoto-ID/tree/0c9779d156f8f04689edc33a47b49b4d1758ea24)
as a separate dependency.

For a standalone check of the 107 pairs, run the
[H-curve verifier](proofs/h_curve/README.md) from this repository with Python 3 and
a C++17 compiler. It recomputes all 1,712 counts, one for each of the eight
images of each member of the 107 pairs.

```sh
python3 -B proofs/h_curve/verify.py
```

## Generate diagrams and run a new search

From the root of this repository, with stable Rust and Cargo installed, try
a small example on each surface.

```sh
cargo build --release --locked
target/release/knotoid_gen 3 plane > planar.tsv
target/release/knotoid_gen 3 sphere > spherical.tsv
```

The generator emits diagrams with one through the specified number of
crossings. Each row gives the visits and crossing signs. In the plane the
third field lists the arcs incident to the outer region. The optional
`--unique` flag identifies reversals only. Omit it to reproduce the raw
enumerations in the paper.

The [reproduction guide](REPRODUCTION.md) explains how to use Knoto-ID to
evaluate the polynomials and prepare classifier inputs for either surface.
The driver uses all eight transformations. When calling the classifier
directly, pass `--involution` to use the same convention.

- [Classification](CLASSIFICATION.md) describes the bounded random search
  (`classify`), deterministic search (`classifydet`), checkpoints and reports.
- [Focused search](FOCUSED_SEARCH.md) explains how to look for and replay
  explicit connections between components.
- [The spherical guide](SPHERICAL_REPRODUCTION.md) covers the spherical input
  format and comparison with the catalogue.

The four report labels are `prime`, `candidate_prime`, `not_prime` and
`composite`. A component retains its smallest representative under
`compare_gc`. The crossing-free diagram and discarded representatives receive
`not_prime`. A certified decomposition marks the whole component
`composite`. The classifier can report a planar representative as `prime`
under the inventory assumption `--complete-through N` and the conditions in
the classification guide. The mathematical proof of primeness is separate.
Equal polynomials alone never establish equivalence, and exhausting a search
budget never establishes inequivalence.

## Tests and local preview

```sh
cargo test --locked
python3 -m unittest discover -s tools/tests
python3 tools/validate_catalogue.py
python3 -m http.server 8000 --directory site
```

Open [the local Atlas](http://localhost:8000/) to browse the diagrams and
invariants. The [Atlas guide](site/README.md) describes the data format and
how to add further crossing ranges. Publishing to GitHub Pages is manual.

The earlier [five-crossing checks](proofs/planar_up_to_five/README.md),
[symmetry calculations](proofs/symmetry_up_to_reversal/README.md) and
[eight focused planar certificates](verification/focused_connections/README.md)
remain available for comparison. Use the Zenodo package for the complete
six-crossing verification.

## Provenance and licensing

The Rust crate originated in `dgound/knotoid_classification_code` at commit
`c1c870c57ecd3be4d52d019fadd886796e5c1d56`. The unrelated `zd` binary was
excluded. The original crate had no licence file or per-file licence headers.
This repository is released under the [MIT licence](LICENSE). KaTeX in
`site/vendor/katex` keeps its own MIT licence.
