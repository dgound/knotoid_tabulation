# Spherical rotation obstruction for 6_35 and 6_39

For a spherical knotoid, the ordered over and under closure knot types are preserved by reversal, while rotation exchanges the two closure types. Consequently, either rotation or reversal followed by rotation would force the over and under closures to have the same ordinary Jones polynomial. The native Knoto-ID calculations below give different ordinary Jones polynomials for the two closures of each source code, so bit 7 is obstructed for both diagrams.

Knoto-ID was run on the explicit cyclic closed Gauss codes recorded in `independent_spherical_rotation_closure_check.json`, using `--input-format=gauss --closure-method=direct --no-diagram-simplification --polynomial-method=recursive`; no arrow-polynomial option was used. Its stderr identifies the invariant as the classical Jones polynomial.

The standard-library helper `signed_height.py` reports its normalized bracket with the inverse A-exponent convention relative to the native Knoto-ID output. For all four closure diagrams, inverting every helper exponent reproduces the native polynomial term-for-term. The proof relies on the native ordinary Jones inequality within each over/under pair; the exponent-convention check is a consistency audit.

| Diagram | Over closure Jones | Under closure Jones |
| --- | --- | --- |
| 6_35 | `A^8 + A^16 - A^20 + A^24 - A^28` | `1` |
| 6_39 | `A^4 - 2A^8 + 3A^12 - 2A^16 + 3A^20 - 2A^24 + A^28 - A^32` | `A^4 + A^12 - A^16` |
