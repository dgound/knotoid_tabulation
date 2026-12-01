# Spherical connection verification bundle (source-based)

This bundle contains 31 primary, replay-verified spherical connection certificates from the frozen round-3,876 search, plus two supplementary audited paths for the same final union. Only the 31 primary certificates were imported. It includes no compiled verifier, checkpoint, search frontier, or raw enumeration inputs. The manifest records endpoint rows, certificate hashes, move counts, audit provenance, and adopted checkpoint hash. The Arrow audit is a consistency check, not diagram-equivalence evidence.

## Verify repository source and build a local verifier

From the root of the maintained knotoid_tabulation repository:

    BUNDLE=/path/to/verification/spherical_reproduction
    (cd "$BUNDLE" && shasum -a 256 -c SHA256SUMS && shasum -a 256 -c BUNDLE_MANIFEST_SHA256)
    shasum -a 256 -c "$BUNDLE/SOURCE_SHA256SUMS"
    cargo build --release --locked --bin gauss_connect
    VERIFIER="$PWD/target/release/gauss_connect"

Add --offline only when dependencies are already available locally. The source checksum list uses repository-relative paths and pins Cargo.toml, Cargo.lock, and Rust files under src/. The original macOS ARM verifier hash is provenance only; another local build need not have the same binary hash.

## Replay the proofs

Replay all 31 imported connections:

    while IFS="$(printf '\t')" read -r job source target; do "$VERIFIER" --verify --sphere "$BUNDLE/jobs.tsv" "$job" "$BUNDLE/certificates/$job.cert" || exit 1; done < "$BUNDLE/jobs.tsv"

Each receipt must begin verified-sphere-v1 and name the requested job. The primary certificates connect 31 component pairs and replay 2549 legal move edges.

The two supplementary files are alternate audited paths for the same final S1572-to-T1045 union and were not imported. Replay these separately:

    while IFS="$(printf '\t')" read -r job source target; do "$VERIFIER" --verify --sphere "$BUNDLE/supplementary_jobs.tsv" "$job" "$BUNDLE/supplementary/$job.cert" || exit 1; done < "$BUNDLE/supplementary_jobs.tsv"

## Reproduce the independent Arrow audit

Original audit summaries used the Knoto-ID 1.4.0 native Arrow engine identified by path and SHA-256 in manifest.json; the executable is not bundled. Set ENGINE to that executable if available, or to a fresh compatible engine and record its new hash in the resulting summary. Another platform need not match the original macOS hash.

    ENGINE=/path/to/polynomial_invariant
    python3 "$BUNDLE/tools/audit_spherical_connections.py" --jobs "$BUNDLE/jobs.tsv" --cert-dir "$BUNDLE/certificates" --verifier "$VERIFIER" --engine "$ENGINE" --output-dir /path/to/fresh/spherical_arrow_audit --workers 8

The independent audit recorded all 31 primary jobs with zero exact oriented Arrow mismatches and zero A-inversion orbit mismatches. The original audit summaries are included under audits/.
