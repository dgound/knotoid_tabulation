# Fresh checks for four reviewed rotation obstructions

Run from any directory with Python 3 and the Knoto-ID `polynomial_invariant` executable available:

```sh
KNOTOID_POLYNOMIAL_INVARIANT=/path/to/polynomial_invariant \
  python3 /path/to/package/baseline/special_no/verify.py
```

The verifier reconstructs the over and under closures for spherical `6_35` and `6_39` from their packaged catalogue codes, checks the cyclic Gauss codes, and recomputes the ordinary Jones polynomials with Knoto-ID. It recomputes the full-boundary two-parameter Alexander-shadow profiles for planar `5_541` and `5_543` at (\mathbb F_{11}, s=1, t=5), including the bit-7 target and the separating color tuple.

One JSON summary is printed to stdout. It includes the four `bindings` rows with their source and target codes. Detailed closure polynomials, profiles, source hashes, and witnesses are written to `verification.json`. The exact upstream checker scripts and portable helper dependencies are listed with hashes in `source_provenance.json`; local paths are used by the runnable verifier.
