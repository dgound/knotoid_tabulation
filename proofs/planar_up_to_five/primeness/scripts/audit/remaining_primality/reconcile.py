#!/usr/bin/env python3
"""Reconcile fresh replay results against the exact 1,137-row catalogue."""
import csv
import hashlib
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / "scripts/audit"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from endpoint_refs import verified_endpoint_map


def read(path):
    return json.loads(path.read_text())


def must_be_verified(path):
    result = read(path)
    assert result.get("verified") is True, path
    return result


def names_from(records, field):
    return set(records.get(field, []))


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    baseline = must_be_verified(AUDIT / "verified_baseline.json")
    divisibility = must_be_verified(AUDIT / "invariant_products/verified_independent_divisibility.json")
    connections = must_be_verified(AUDIT / "missing_connections/verified_connections.json")
    seeds = must_be_verified(AUDIT / "height_closure/verified_seeds.json")
    first = must_be_verified(HERE / "verified_new_proofs.json")
    second = must_be_verified(HERE / "verified_lift_proofs.json")
    third = must_be_verified(HERE / "verified_positive_alexander.json")
    fourth = must_be_verified(HERE / "verified_bridge_primality.json")
    endpoint_map = verified_endpoint_map()

    sphere_rows = baseline["sphere_trivial"]["catalog_matches"]
    assert isinstance(sphere_rows, list)
    sphere = {r["name"] for r in sphere_rows}
    dbc = set(baseline["seed_connections"]["conditional_nondivisible_nonseed_names"])
    fresh_dbc = names_from(divisibility.get("names_by_criterion", {}),
                           "conditional_nondivisible_nonseed_names")
    assert dbc == fresh_dbc
    seed_records = baseline["seed_connections"]["seeds"]
    seed_names = {r["name"] for r in seed_records}
    assert seed_names == {r["name"] for r in seeds["seeds"]}
    prime_refs = names_from(connections.get("names_by_outcome", {}),
                            "spherical_prime_reference")
    base = sphere | dbc | seed_names | prime_refs
    assert len(set(baseline["covered_names"])) == 804
    assert set(baseline["covered_names"]) == sphere | dbc | seed_names
    assert len(base) == 875, (len(sphere), len(dbc), len(seed_names), len(prime_refs), len(base))
    assert len(sphere) == 278 and len(dbc) == 506 and len(seed_names) == 20 and len(prime_refs) == 71

    additions = [
        set(first["new_planar_primes_from_spherical_prime_references"])
        | set(first["new_planar_primes_with_composite_spherical_images"]),
        set(second["additional_planar_prime_names"]),
        set(third["additional_planar_prime_names"]),
        set(fourth["additional_planar_prime_names"]),
    ]
    expected_sizes = (142, 41, 55, 24)
    groups = [base, *additions]
    for got, expected in zip(map(len, additions), expected_sizes):
        assert got == expected, (got, expected)
    seen = set()
    for group in groups:
        assert seen.isdisjoint(group), "proof-stage catalogue name overlap"
        seen |= group

    catalogue = AUDIT / "output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt"
    with catalogue.open(newline="") as f:
        catalogue_names = {row["name"] for row in csv.DictReader(f, delimiter="\t")}
    assert len(catalogue_names) == 1137
    assert seen == catalogue_names
    transfer_sets = {
        "added142": first.get("endpoint_reference_transfers", {}),
        "lift41": second.get("endpoint_reference_transfers", {}),
        "alexander55": third.get("endpoint_reference_transfers", {}),
        "bridge24": fourth.get("transferred_names_and_references", {}),
    }
    for stage_name, records in transfer_sets.items():
        for name, refs in records.items():
            assert name in catalogue_names and refs
            assert set(refs) <= endpoint_map["all"].get(name, set()), (
                stage_name, name, refs, endpoint_map["all"].get(name, set()))
    routes = {}
    def add_route(names, label, certificate):
        for name in names:
            assert name not in routes, ("duplicate proof route", name, label, routes.get(name))
            routes[name] = {"route": label, "certificate": certificate}

    add_route(sphere, "baseline_sphere_trivial", "scripts/audit/verified_baseline.json")
    add_route(dbc, "baseline_dbc_divisibility", "scripts/audit/verified_baseline.json")
    add_route(seed_names, "baseline_spherical_prime_seed", "scripts/audit/height_closure/verified_seeds.json")
    add_route(prime_refs, "connected_prime_reference", "scripts/audit/missing_connections/verified_connections.json")
    add_route(first["new_planar_primes_from_spherical_prime_references"],
              "added142_prime_reference", "scripts/audit/remaining_primality/verified_new_proofs.json")
    add_route(first["new_planar_primes_with_composite_spherical_images"],
              "added142_composite_image", "scripts/audit/remaining_primality/verified_new_proofs.json")
    add_route(second["additional_planar_prime_names"], "lift41",
              "scripts/audit/remaining_primality/verified_lift_proofs.json")
    add_route(third["additional_planar_prime_names"], "alexander55",
              "scripts/audit/remaining_primality/verified_positive_alexander.json")
    add_route(fourth["additional_planar_prime_names"], "bridge24",
              "scripts/audit/remaining_primality/verified_bridge_primality.json")
    assert set(routes) == catalogue_names
    result = {
        "schema": "verified-primeness-coverage-v1",
        "verified": True,
        "catalogue_entries": len(catalogue_names),
        "covered_entries": len(seen),
        "counts": {
            "baseline_sphere_trivial": len(sphere),
            "baseline_dbc_nondivisible": len(dbc),
            "baseline_spherical_prime_seeds": len(seed_names),
            "baseline_connected_prime_references": len(prime_refs),
            "baseline_total": len(base),
            "additional_stages": list(expected_sizes),
            "final_total": len(seen),
        },
        "catalogue_names": sorted(seen),
        "proof_routes": {name: routes[name] for name in sorted(routes)},
        "endpoint_reference_transfers": transfer_sets,
        "sha256": {
            "catalogue": sha256(catalogue),
            "fixture_archive": sha256(PACKAGE / "data/fixtures.tar.gz"),
            "verified_baseline": sha256(AUDIT / "verified_baseline.json"),
            "verified_divisibility": sha256(AUDIT / "invariant_products/verified_independent_divisibility.json"),
            "verified_seeds": sha256(AUDIT / "height_closure/verified_seeds.json"),
            "verified_connections": sha256(AUDIT / "missing_connections/verified_connections.json"),
            "stage142": sha256(HERE / "verified_new_proofs.json"),
            "stage41": sha256(HERE / "verified_lift_proofs.json"),
            "stage55": sha256(HERE / "verified_positive_alexander.json"),
            "stage24": sha256(HERE / "verified_bridge_primality.json"),
        },
        "proof_scope": "Finite catalogue-entry coverage under the admissible planar-product convention; does not assert pairwise distinct isotopy classes or type-level crossing-bounded exhaustiveness.",
    }
    (HERE / "verified_coverage.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
