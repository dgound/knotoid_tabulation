# Standalone note calculations

This directory contains the (4_{80}) worked count, the disjoint table for the other 35 cases, and a portable verification bundle. The bundle includes all 36 prepared presentations/reconstruction records, all 36 completed S5 profiles, batch metadata, and the compact geometry/profile audit records cited by the note (`hgraph36_independent_audit.json`, `target_geometry_audit.json`, `auxiliary_crossing_event_audit.json`, `target_profile_transform_audit.json`, `root_profile_verification.json`, and `root_elimination_verification.json`). Pinned source files and manuscript files were left unchanged.

## Note artifacts

- `4_80_miniature.tex`: one-relator finite-count derivation and successful permutation tuples.
- `4_80_calculation.tex` and `4_80_verification.json`: reduced presentation, edge meridian reconstruction, and machine-readable original relators/reconstruction words.
- `grouped_table.tex`: disjoint first-separator assignment for the 35 cases other than (4_{80}), grouped by condition and common nonzero source-minus-reverse difference. The condition totals are 23, 6, 5, and 1.
- `grouped_table_full_counts.tex`: overlapping supplement with exact ordered count pairs.
- `grouping.json`: full mapping for all 36 cases, including (4_{80}).

## Portable profile recomputation

`verification/s5/` has the native source `symmetric_group_profile.cpp`, the 36 text presentations, and the reference TSVs. To compile and recompute:

```sh
c++ -O3 -std=c++17 verification/s5/symmetric_group_profile.cpp -o verification/s5/symmetric_group_profile
python3 recompute_all_profiles.py
```

The helper's command format is `symmetric_group_profile DEGREE INPUT OUTPUT SECONDS ASSIGNMENT_CAP`. For example:

```sh
verification/s5/symmetric_group_profile 5 verification/s5/inputs/4_80.txt verification/recomputed_s5/4_80_S5.tsv 60 12096000
```

All cases have four free generators, so the complete normalized assignment count is (7\cdot120^3=12{,}096{,}000). The instructions use this exact safe cap, a 60-second native time limit, and a 60-second external per-case timeout. `recompute_all_profiles.py` writes separate outputs and compares all profile entries with the bundled TSVs. The C++ source compiled successfully during this check; the 36 enumerations were not rerun.

Run the lightweight checks from this directory:

```sh
python3 verify_bundle.py
python3 verify_profiles.py
python3 verify_4_80_miniature.py
```

## Presentation extraction provenance

The final prepared presentations are included, so recomputing the counts does not require the upstream extraction pipeline. Rebuilding those presentations from diagrams requires the original workspace datasets and scripts. Their paths and SHA-256 hashes are recorded here and in `verification/input_preparation_provenance.json`; no large upstream extraction datasets or unrelated historical proofs are copied into this bundle.

| Preparation dependency | SHA-256 |
|---|---|
| `prepare_inputs.py` | `4395fe45776b9e58ad6336f94ab01f2957cb5fa84676c0fd5f90d79944df97f0` |
| `hgraph_extraction_pilot.py` | `362b6ae398da06c3fdd98502c38fc61aa23c1f05f6efd7476d490a6311cb7c62` |
| `hgraph_s3_pilot.py` | `19b02abc3812d6f8f7d6241e61d584e21b619f1878eb78533a814650f47896c0` |
| `/Users/dimos/Documents/GitHub/knotoid_classification_code/biquandle_certificates/tools/conversion_audit.py` | `fc40c6a38a4cedf7b95e851fdc76c607e951c7596c98d5cb43db96683d194e55` |
| `hgraph_rotation_diagnostic.py` | `50473ad69fa2de98f8f3e93bc38c7bb05d0dc021bd73bd9b3afb49634f2b3462` |
| `hgraph_s4_batch.py` | `35b802fe1b4522728cdbcc9bd33a019c8763a22c51d172f6d9946bccb265292f` |
| `root_task_manifest.json` | `a6deffc842b0c7c5ebd7173e3d9b78341606a71ec2daa7d18563f41cb8c10af0` |
| `cases36.json` | `9b0248b55acec78148d80cd8df423766f6be063746e01993b39ea4be444841df` |
| `root_input_verification.json` | `dbd328f95fe6078ff667620137b3ffee3f8d10f266f4d906a281beb667aa0873` |
| `planar_residuals.jsonl` | `02a5b9e7f5ec52846ec12eeece6b12f1c5ea0c10a9f370c7e1148287b26a96d1` |
| `hgraph_s3_batch.json` | `1922aa8e0e757e9422ae6d5c45a98307328ecb18743f65560b154b9d55f60995` |
| `hgraph_s4_all.json` | `22a8d7abc5ec6056926bbfe275296f07a71cb1d8038b3613d661650e8f496ee6` |
| `hgraph_extraction_pilot.json` | `16b1e6caa4e58885e62d0dcd913ba91824ef4c673db4077a248bff922b0ff594` |
| `hgraph_rotation_diagnostic.json` | `498c0d6d762b46665f39a7522ddd9dde0e84612c29e20dc1065d4562d55268c6` |
| `H_GRAPH_INVARIANT.md` | `efb044a5a29aedee0e0429e42af2e14b46787eba01a7e854c4902fd72ef61744` |
| `H_GROUP_RESULTS.md` | `fc78e87bb2ea21a14c75df3669d9d183ba671ee1da445145a4523b1d9d146741` |

The bundled C++ source SHA-256 is `525d8e657775f3c9a62358d6300dcccb263ac6a0f548ec9d9888879026d06d9f`. All counts are raw homomorphism counts with S5 conjugacy-class weights included, not conjugacy-orbit counts. The profile is a necessary obstruction only.
