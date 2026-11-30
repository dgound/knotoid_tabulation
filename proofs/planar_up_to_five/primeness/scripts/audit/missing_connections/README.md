# Spherical connection audit

This audit concerns the **spherical images** of 143 planar catalogue entries. It does not alter or relabel the planar catalogue. A change of exterior face preserves the spherical image and is recorded as a spherical-only step; it does not certify planar equivalence. A composite spherical image also does not imply a composite planar knotoid.

## Current verified status

The independent replay verifies spherical connections for all 143 entries:

| Outcome | Count | Meaning |
| --- | ---: | --- |
| Spherical prime reference | 71 | Connected to a reference with an independent spherical primeness certificate. |
| Spherical composite reference | 36 | Connected to a product whose two spherical factors were independently shown nontrivial. |
| Endpoint reference; primeness pending | 36 | Connected to an endpoint catalogue reference whose spherical primeness has not been established. |
| Unconnected | 0 | All selected spherical images are connected within the verified path inventory. |

The 36 endpoint-reference cases remain pending because only 20 of the 41 endpoint entries have independent primeness certificates; the other 21 are not treated as prime. The 71 prime-reference outcomes include the seven entries resolved by the targeted bidirectional search.

The connection gap is closed for all 143 entries, but connection alone does not settle primeness for 72 of them: 36 have spherical-composite references and 36 reach endpoint references whose primeness is pending.

For the other 71 entries, the verified spherical-prime connections supply the missing hypothesis of the existing DBC nondivisibility criterion. The independent coverage check confirms that these 71 are disjoint from the previous 804 covered entries and all have verified nondivisibility. The admissible-product primeness arguments therefore cover 875 of 1,137 catalogue entries; 262 remain outside these arguments.

The latest verified reports are [paths.json](paths.json) and [verified_connections.json](verified_connections.json). All 143 requested paths replay successfully. Search failures in earlier bounded attempts were not treated as evidence of inequivalence.

## Evidence and inputs

The 143 targets are the nonseed entries that are nondivisible by the saved product polynomial and whose normal component does not match one of the 41 endpoint catalogue components. [targets.json](targets.json) preserves their exact original and normalized codes, raw generator row IDs, component IDs, source hashes, and the streamed label summary.

The audit uses the saved independent divisibility result and its verifier, the aligned generator and component labels, the verified forest through five crossings, the product and local-knot-insertion references, and verified archive traces. Qualified product references require saved nontriviality evidence and an endpoint exterior face for each factor; their exact factorizations were independently checked. The endpoint-exterior condition makes each invariant-nontrivial factor spherical-nontrivial by Turaev's Section 3.2 argument; see [height_closure/PROOF.md](../height_closure/PROOF.md). The verifier reports 9 product terminals independently refactored and 7 nontrivial endpoint-exterior factors checked.

Recorded input hashes:

- Generator: `5e1501f6f2a8df2f7b78dad62e7ccd97fd273a56dcc4a3efaa95764c4b22aa6c`
- Component labels: `ed2c97eca7d9e943858903cdd4960f4983673b9d1bdbcce8312c03eb6ccc31d1`
- Independent divisibility result: `eee3d2ae57985bf2021270834f851f9791ee469e9e59376b9c66b9350b9a44dd`
- Verified forest through five crossings: `1249cb241c3bdf0440cc25ea171ee24ca7206a0ac324999071322784089c2efc`

The exact provenance and output hashes are recorded in the JSON reports. The verified path file hash is `d15f9520f28fefb6375577348959d15ead3450b603a4489f33197ab2938d7b74`.

## Replay and bounded runs

Run scripts through the local wrapper from the project directory. It checks the Podman VM is configured for at most 2 GiB, preserves a VM that was already running, and applies hard Linux limits of 256 MiB address space and 120 CPU seconds, with a 120-second wall timeout.

```sh
bash composite_audit_20261129/missing_connections/run_bounded.sh extract_paths.py
bash composite_audit_20261129/missing_connections/run_bounded.sh verify_connections.py
```

These two commands replay the saved certificates; no discovery search is required. The saved `search_targets.json` is the earlier discovery snapshot and should be retained with the certificates.

The fresh search used six or seven crossings, one increasing move per search branch, depth eight, 2,000 states per root, eight seconds per root, and 100 seconds per batch. The final two paths join branches grown from both ends; `search_meet_root.py` and `meet_search_report.json` record that search, with at most 10,000 retained reference-side nodes. The independent verifier's final reported peak RSS was 34,074,624 bytes; the highest recorded path-building peak was 97,087,488 bytes, below the hard 256 MiB address-space limit.

## Claim boundary

These results identify spherical-image connections only. Reidemeister moves are replayed on exact diagram states, while face-forgetting steps are checked only for equality of the spherical diagram. No conclusion about planar-catalogue equivalence, or about primeness/compositeness of an unproved endpoint, follows from a spherical connection alone.
