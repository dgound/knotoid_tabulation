#!/usr/bin/env python3
"""Replay the 20 named spherical-prime seed certificates from pinned evidence."""
import csv
import hashlib
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / "scripts/audit"
sys.path.insert(0, str(PACKAGE / "vendor"))
sys.path[:0] = [str(AUDIT / "height_closure"), str(AUDIT / "invariant_products")]

from tools.knotoid_plot.model import Diagram
from tools.lower_crossing.polynomials import parse_polynomial
from tools.unresolved_obstructions.signed_height import shortest_shortcuts
from verify_closures import direct_closure, normalized_bracket
from fractions import Fraction


def closed_faces(word, signs):
    """Rebuild the planar rotation-system faces of a closed Gauss diagram."""
    n = len(signs)
    length = 2 * n
    assert len(word) == length
    rotations = {}
    for crossing, sign in enumerate(signs, 1):
        over, under = word.index(crossing), word.index(-crossing)
        oo, oi = ((over + 1) % length, 0), (over, 1)
        uo, ui = ((under + 1) % length, 0), (under, 1)
        rotations[crossing] = [oo, uo, oi, ui] if sign > 0 else [oo, ui, oi, uo]
    owner = {dart: crossing for crossing, cycle in rotations.items() for dart in cycle}
    darts = {(arc, end) for arc in range(length) for end in (0, 1)}
    assert set(owner) == darts
    unseen, faces = set(darts), []
    while unseen:
        start = min(unseen)
        face, current = [], start
        while current in unseen:
            unseen.remove(current)
            face.append(current)
            opposite = (current[0], 1 - current[1])
            cycle = rotations[owner[opposite]]
            current = cycle[(cycle.index(opposite) + 1) % 4]
        assert current == start
        faces.append(face)
    assert len(faces) == n + 2
    return faces


def prime_alternating_check(word):
    n, length = max(map(abs, word), default=0), len(word)
    assert n and all((word[i] > 0) != (word[(i + 1) % length] > 0)
                     for i in range(length))
    edges = [(abs(word[i]), abs(word[(i + 1) % length])) for i in range(length)]
    for size in range(1, n):
        for mask in range(1, (1 << n) - 1):
            if mask.bit_count() != size:
                continue
            cut = sum(
                bool(mask & (1 << (a - 1))) != bool(mask & (1 << (b - 1)))
                for a, b in edges
            )
            assert cut >= 4, (size, mask, cut)


def key(word, signs, exterior):
    return (tuple(map(int, word)),
            tuple(1 if x == "+" else -1 for x in signs),
            tuple(sorted(map(int, exterior))))


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    seeds_doc = read_json(AUDIT / "height_closure/certified_spherical_seeds.json")
    seeds = seeds_doc["seeds"]
    assert len(seeds) == 20
    assert seeds_doc["counts"] == {
        "height_one_unknot_closure": 8,
        "height_one_prime_closure": 8,
        "knot_type_prime_alternating_closure": 4,
        "total": 20,
    }
    catalog_path = AUDIT / "output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt"
    catalog = {}
    with catalog_path.open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            catalog[row["name"]] = key(row["gc1"].split(), row["gc2"], row["gc3"].split())

    by_code = {}
    seed_codes = {
        key(x["gauss_word"], x["crossing_signs"], x["exterior_arcs"])
        for x in seeds
    }
    generator = AUDIT / "output/lower_crossing_20261003/generator_5_plane.tsv"
    source_hash = hashlib.sha256()
    with generator.open("rb") as f:
        for row_id, raw in enumerate(f, 1):
            source_hash.update(raw)
            if len(by_code) < len(seeds):
                g, s, e = raw.decode().rstrip("\n").split("\t")
                k = key(g.split(), s, e.split())
                if k in seed_codes:
                    by_code[k] = row_id
    assert row_id == 823904
    assert source_hash.hexdigest() == "5e1501f6f2a8df2f7b78dad62e7ccd97fd273a56dcc4a3efaa95764c4b22aa6c"

    verified_unknot = read_json(AUDIT / "height_closure/verified_closures.json")
    verified_prime = read_json(AUDIT / "height_closure/verified_prime_closures.json")
    unknot_rows = {r["name"]: r for r in map(json.loads, (AUDIT / "height_closure/unknot_closure_reductions.jsonl").open())}
    prime_rows = {r["name"]: r for r in map(json.loads, (AUDIT / "height_closure/prime_alternating_closure_certificates.jsonl").open())}
    alternating_doc = read_json(AUDIT / "invariant_products/alternating_closure_certificates.json")
    alternating_rows = {r["name"]: r for r in alternating_doc["diagrams"]}
    assert verified_unknot["failures"] == verified_prime["failures"] == 0
    verified_names = set(verified_unknot["names"]) | set(verified_prime["names"])

    certified = []
    for seed in seeds:
        name = seed["name"]
        code = key(seed["gauss_word"], seed["crossing_signs"], seed["exterior_arcs"])
        assert name in catalog and catalog[name] == code, name
        assert code in by_code, name
        word, signs, exterior = code
        assert len(signs) == seed["crossings"] and len(word) == 2 * len(signs)
        diagram = Diagram(word, signs, exterior)
        diagram.check_planar()
        # The designated exterior arcs must identify one actual face.
        assert sum({a for a, _ in face} == set(exterior) for face in diagram.faces) == 1
        assert (0 in exterior) or (len(word) in exterior), name
        invariants = seed.get("planar_invariants", {})
        if invariants:
            la = parse_polynomial(invariants["loop_arrow_polynomial"])
            dbc = parse_polynomial(invariants["dbc_polynomial"])
            assert la != parse_polynomial("1") or dbc != parse_polynomial("v"), name
            shortest = shortest_shortcuts(word, ["+" if x > 0 else "-" for x in signs])
            assert len(shortest[0]) <= seed["shortcut_length_upper_bound"] == 1
            assert len(shortest[0]) == 1
            if seed["category"] == "height_one_unknot_closure":
                assert name in unknot_rows and name in verified_names
                row = unknot_rows[name]
                assert row["closure"] == seed["unknot_closure"]
                assert tuple(map(tuple, row["shortcut"])) in {
                    tuple(path) for path in shortest
                }
            else:
                assert name in prime_rows and name in verified_names
                assert seed["prime_polynomial_divides_other_closure"] is False
                assert tuple(map(tuple, prime_rows[name]["shortcut_path"])) in {
                    tuple(path) for path in shortest
                }
                cert = prime_rows[name]["reduction_to_prime_alternating_diagram"]
                assert cert["prime_graph_audit"]["alternating"]
                assert cert["prime_graph_audit"]["connected"]
                assert cert["prime_graph_audit"]["two_edge_cut"] is None
        else:
            assert name in alternating_rows
            row = alternating_rows[name]
            assert key(row["gauss_word"], row["crossing_signs"], row["exterior_arcs"]) == code
            assert row["endpoint_arcs_both_exterior"] is True
            assert 0 in exterior and len(word) in exterior
            # Both knotoid ends lie in the same exterior face, so the actual
            # closure uses no crossing. Rebuild its planar closed rotation system.
            closed_word, closed_signs = direct_closure(
                {"word": word, "signs": ["+" if x > 0 else "-" for x in signs]},
                "under", [],
            )
            assert closed_word and len(closed_signs) == len(signs)
            closed_faces(closed_word, closed_signs)
            prime_alternating_check(closed_word)
            bracket = normalized_bracket(closed_word, closed_signs)
            assert bracket != {0: Fraction(1)}
            assert row["cyclic_over_under_alternating"] and row["no_two_edge_cut"]
        certified.append({
            "name": name,
            "catalog_code": {"word": list(word), "signs": list(signs), "exterior": list(exterior)},
            "generator_row_id": by_code[code],
            "category": seed["category"],
        })

    assert len({r["name"] for r in certified}) == 20
    result = {
        "schema": "verified-spherical-prime-seeds-v1",
        "verified": True,
        "count": len(certified),
        "counts_by_category": {
            "height_one_unknot_closure": 8,
            "height_one_prime_closure": 8,
            "knot_type_prime_alternating_closure": 4,
        },
        "catalog_sha256": digest(catalog_path),
        "generator_sha256": source_hash.hexdigest(),
        "source_seed_sha256": digest(AUDIT / "height_closure/certified_spherical_seeds.json"),
        "seeds": certified,
        "limitations": "Planar invariant values are pinned inputs and checked against the trivial values; this verifier does not recompute those polynomials from diagrams. The closure and closed-knot reductions, diagram planarity, endpoint placement, and named catalogue bindings are replayed.",
    }
    output = AUDIT / "height_closure/verified_seeds.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"verified_spherical_prime_seeds": len(certified), "output": str(output)}))


if __name__ == "__main__":
    main()
