# Independent S5 input and profile checks

All 36 source H presentations and their bit-7 target H presentations passed independent binding and geometry checks. The full source and target S5 profiles agree under the prescribed edge transformation for all 36 cases. Each source profile is asymmetric under that transformation; this is a finite-profile obstruction candidate only, subject to the marked H-graph model and original-exterior interpretation. It does not itself assign planar equivalence status.

## Checks

- [36 source bindings, exterior faces, H relators, and normalized S5 inputs](hgraph36_independent_audit.json): exact catalogue/residual/root binding; independent source dual routes and exterior faces; zero-edge source restriction; H genus and merged exterior; independently reconstructed original relators equal the serialized S5 inputs.
- [72 auxiliary crossing event checks](auxiliary_crossing_event_audit.json): route events, upper/lower labels, crossing signs, branch order, zero-edge placement, and lane choices all pass. Lane-order independence uses the documented standard-rail isotopy argument.
- [36 target H geometry checks](target_geometry_audit.json): exact target source/exterior, genus-zero faces, and merged exterior boundary all pass.
- [S3/S4 golden comparisons](s3_s4_golden_audit.json): all 36 full profiles match the saved S3 and S4 profiles exactly; profile sums match weighted homomorphism totals.
- [S5 conjugacy weighting and profile totals](s5_weighting_count_audit.json): class sizes sum to 120; assignment weighting and profile totals check for all source and target cases.
- [Target profile transformation comparison](target_profile_transform_audit.json): all 36 complete target profiles equal the corresponding transformed source profiles, with no mismatches.
- [Alternate target eliminations](target_alt_tietze_manifest.json): 12 target presentations needed bounded safe-Tietze order variants to reach free rank 4; all 12 completed full S5 enumeration.

The S5 profile remains a necessary-condition screen for the chosen compactified marked H-graph model. Equal transformed profiles would be inconclusive; the observed source asymmetry is only an obstruction candidate until root review confirms the model and exterior interpretation. No manuscript, catalogue, or maintained repository file was changed.
