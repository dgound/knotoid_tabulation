# Reproduction dependencies

The complete check uses Python 3 with NumPy and SciPy, Knoto-ID's `polynomial_invariant` executable, and a C++17 compiler. The finite group counter is compiled from the included source. The certificate replay uses the included Python verifier; Rust is optional.

NumPy and SciPy supply the integer-programming layout used in the four nonabelian homotopy checks. The other Python arithmetic and certificate checks use the standard library. The validation environment has Python 3.11, NumPy 1.26.4 and SciPy 1.11.4. Install dependencies in the interpreter used to run the checks; the package does not select a machine-specific Python installation.

Knoto-ID computes the arrow and loop-arrow polynomials from the supplied transformed Gauss codes. The validation executable reports version 1.4.0. The maintained source checkout is:

- Repository: <https://github.com/dgound/Knoto-ID>
- Source commit: `0c9779d156f8f04689edc33a47b49b4d1758ea24`
- Build dependencies: CMake, a C++ compiler, and Boost (graph, random and regex), as documented in that repository's README.

Supply the installed executable explicitly:

```sh
python3 verify.py --knotoid-binary /path/to/polynomial_invariant
```

Alternatively, set `KNOTOID_POLYNOMIAL_INVARIANT` to that executable. The verification reports record the actual executable used and compare freshly computed values with the pinned reference results. No workstation-specific executable is included in this package.

Set `CXX` to a C++17 compiler if `c++` is unavailable. `--saved-s5` skips only the fresh C++ enumeration and instead checks the archived profiles; it still reconstructs the H-curve presentations and runs the earlier evidence checks.
