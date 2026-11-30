#!/usr/bin/env python3
"""Independent verification of five low-bridge lift primeness certificates."""
import itertools
import json
import math
import sys
from pathlib import Path
from endpoint_refs import refs_for, verified_endpoint_map, verified_nondivisible_names
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))


HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
sys.path[:0] = [str(HERE), str(AUDIT / "height_closure")]
from verify_lift_proofs import reconstruct, load, key, require_limits, closed_faces
from verify_positive_alexander import integer_fox, determinant_integer
from verify_closures import normalized_bracket

TARGETS = ("5_7", "5_14", "5_16", "5_17", "5_421")


def independently_number_arcs(word, signs):
    """Rebuild arcs cyclically from negative (under) visit positions."""
    n = len(signs)
    under = [(pos, -visit) for pos, visit in enumerate(word) if visit < 0]
    if n == 0 or len(under) != n:
        raise ValueError("expected one underpass per crossing")
    under_position_by_crossing = {crossing: pos for pos, crossing in under}
    if set(under_position_by_crossing) != set(range(1, n + 1)):
        raise ValueError("underpass crossing labels do not match signs")
    incoming, outgoing = {}, {}
    for j, (_, crossing) in enumerate(under):
        outgoing[crossing] = j
        incoming[crossing] = (j - 1) % n
    over = {}
    for pos, visit in enumerate(word):
        if visit > 0:
            prior = [j for j, (under_pos, _) in enumerate(under) if under_pos < pos]
            over[visit] = (prior[-1] if prior else n - 1)
    if set(over) != set(range(1, n + 1)):
        raise ValueError("expected one overpass per crossing")
    return [{"crossing": c, "over_arc": over[c], "under_in_arc": incoming[c],
             "under_out_arc": outgoing[c], "sign": "+" if signs[c - 1] == 1 else "-"}
            for c in range(1, n + 1)]


def verify_color_certificate(saved, crossings, n):
    if saved.get("status") != "wirtinger_number_at_most_seed_count":
        raise AssertionError(f"missing successful seed-set certificate: {saved.get('name')}")
    if saved.get("crossings") != crossings:
        raise AssertionError(f"saved crossing-arc assignment differs: {saved.get('name')}")
    seeds = saved["seed_arcs"]
    if not seeds or len(seeds) > 3 or len(set(seeds)) != len(seeds):
        raise AssertionError(f"invalid seed arcs: {saved.get('name')}")
    if saved.get("wirtinger_number_upper_bound") != len(seeds):
        raise AssertionError(f"seed count and bound disagree: {saved.get('name')}")
    colors = [None] * n
    for color, arc in enumerate(seeds):
        if not 0 <= arc < n:
            raise AssertionError(f"seed arc out of range: {saved.get('name')}")
        colors[arc] = color
    by_crossing = {row["crossing"]: row for row in crossings}
    sequence = saved.get("propagation_sequence", [])
    for step_no, step in enumerate(sequence):
        c = by_crossing.get(step["crossing"])
        if c is None or step["over_arc"] != c["over_arc"]:
            raise AssertionError(f"wrong crossing/over arc at {saved.get('name')} step {step_no}")
        pair = {c["under_in_arc"], c["under_out_arc"]}
        donor, target = step["donor_under_arc"], step["target_under_arc"]
        if {donor, target} != pair or donor == target:
            raise AssertionError(f"wrong underarc pair at {saved.get('name')} step {step_no}")
        if colors[c["over_arc"]] is None or colors[donor] is None or colors[target] is not None:
            raise AssertionError(f"unjustified/non-discovery propagation at {saved.get('name')} step {step_no}")
        if step["color_id"] != colors[donor]:
            raise AssertionError(f"color mismatch at {saved.get('name')} step {step_no}")
        colors[target] = colors[donor]
    if any(color is None for color in colors) or colors != saved["final_arc_colors"]:
        raise AssertionError(f"saved sequence does not color every arc: {saved.get('name')}")
    return {"seed_arcs": seeds, "propagation_steps": len(sequence),
            "final_arc_colors": colors, "wirtinger_number_upper_bound": len(seeds)}


def normalize_alexander(raw):
    raw = {int(e): int(c) for e, c in raw.items() if int(c)}
    if not raw:
        raise AssertionError("zero Alexander minor")
    content = 0
    for c in raw.values():
        content = math.gcd(content, abs(c))
    if content != 1:
        raise AssertionError(f"Alexander determinant is not primitive: content {content}")
    lo = min(raw)
    q = {e - lo: c for e, c in raw.items()}
    if q[max(q)] < 0:
        q = {e: -c for e, c in q.items()}
    if abs(sum(q.values())) != 1:
        raise AssertionError("Alexander polynomial does not have unit value at t=1")
    degree = max(q)
    if not all(q.get(e, 0) == q.get(degree - e, 0) for e in range(degree + 1)):
        raise AssertionError("Alexander polynomial is not reciprocal")
    return q


def polynomial_product(a, b):
    out = {}
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i + j] = out.get(i + j, 0) + x * y
    while out and out[max(out)] == 0:
        del out[max(out)]
    lo = min(out) if out else 0
    q = [out.get(i, 0) for i in range(lo, max(out) + 1)] if out else []
    if q and q[-1] < 0:
        q = [-x for x in q]
    return q


def minkus_two_bridge_polynomials(p):
    """Generate normalized Alexander polynomials for all odd q modulo p."""
    if p not in (3, 5, 7):
        raise ValueError("this finite table is for determinant 3, 5, or 7 only")
    found = {}
    records = []
    for q in range(1, p, 2):
        if math.gcd(q, p) != 1:
            continue
        exponent = 0
        coeffs = {}
        exponent_path = [0]
        for k in range(p):
            coeffs[exponent] = coeffs.get(exponent, 0) + (-1) ** k
            if k < p - 1:
                i = k + 1
                exponent += (-1) ** (i * q // p)
                exponent_path.append(exponent)
        coeffs = {e: c for e, c in coeffs.items() if c}
        lo = min(coeffs)
        poly = [coeffs.get(e, 0) for e in range(lo, max(coeffs) + 1)]
        if poly[-1] < 0:
            poly = [-x for x in poly]
        found[tuple(poly)] = True
        records.append({"p": p, "q": q, "partial_exponents": exponent_path,
                        "normalized_alexander_polynomial": poly})
    return sorted(found), records


def bracket_product(a, b):
    out = {}
    for i, x in a.items():
        for j, y in b.items():
            out[i + j] = out.get(i + j, 0) + x * y
    return {e: c for e, c in out.items() if c}


def main():
    caps = require_limits()
    original = {r["name"]: r for r in load(AUDIT / "invariant_products/independent_divisibility.json")["results"]}
    lift_entries = {r["name"]: r for r in load(HERE / "lift_screen.json")["entries"]}
    alex_records = {r["name"]: r for r in load(HERE / "alexander_genus_screen.json")["records"]}
    bridge_screen = {r["name"]: r for r in load(HERE / "wirtinger_bridge_screen.json")["results"]}
    rebuilt = {}
    for name in TARGETS:
        entry = lift_entries[name]
        source = key(original[name]["catalog_exact_code"])
        assert source == key(entry["source"]), f"source binding mismatch for {name}"
        assert 0 in source[2] or len(source[0]) in source[2], f"catalogue diagram is not endpoint-normal: {name}"
        rebuilt[name] = reconstruct(entry, source)

    coloring_checks = []
    for name in TARGETS:
        word, signs = rebuilt[name]
        crossings = independently_number_arcs(word, signs)
        saved = bridge_screen[name]
        assert tuple(saved["diagram"]["word"]) == word
        assert tuple(1 if c == "+" else -1 for c in saved["diagram"]["signs"]) == signs
        coloring_checks.append({"name": name, **verify_color_certificate(saved, crossings, len(signs))})

    alexander_checks = []
    determinant_by_name = {}
    for name in TARGETS:
        word, signs = rebuilt[name]
        record = alex_records[name]
        assert tuple(record["word"]) == word
        assert tuple(1 if c == "+" else -1 for c in record["crossing_signs"]) == signs
        raw = {int(e): int(c) for e, c in record["alexander_determinant_raw"].items()}
        n = len(signs)
        if not raw or min(raw) < 0 or max(raw) > n - 1:
            raise AssertionError(f"unexpected Fox minor degree for {name}")
        checks = []
        for t in range(n + 1):
            computed = determinant_integer(integer_fox(word, signs, t))
            expected = sum(c * (t ** e) for e, c in raw.items())
            assert computed == expected, (name, t, computed, expected)
            checks.append({"t": t, "integer_Fox_minor": computed,
                           "raw_polynomial_evaluation": expected})
        poly = normalize_alexander(raw)
        saved_poly = {int(e): int(c) for e, c in record["alexander_polynomial_normalized"]["coefficients"].items()}
        assert poly == saved_poly, f"normalized Alexander mismatch for {name}"
        determinant = abs(sum(c * ((-1) ** e) for e, c in poly.items()))
        determinant_by_name[name] = determinant
        alexander_checks.append({"name": name, "alexander_polynomial": {str(e): c for e, c in sorted(poly.items())},
                                "determinant": determinant, "fox_minor_evaluations": checks,
                                "normalization_checks": {"content": 1, "delta_at_one_abs": 1,
                                                         "reciprocal": True}})
    assert determinant_by_name == {"5_7": 9, "5_14": 35, "5_16": 21,
                                  "5_17": 49, "5_421": 9}

    # Minkus formula table, independently regenerated from every admissible q.
    generated = {p: minkus_two_bridge_polynomials(p) for p in (3, 5, 7)}
    expected_table = {3: [[1, -1, 1]],
                      5: [[1, -3, 1], [1, -1, 1, -1, 1]],
                      7: [[1, -1, 1, -1, 1, -1, 1], [2, -3, 2]]}
    for p, (polys, _) in generated.items():
        assert [list(x) for x in polys] == expected_table[p], (p, polys)

    alexander_product_exclusions = []
    factor_determinants = {35: (5, 7), 21: (3, 7), 49: (7, 7)}
    for name in ("5_14", "5_16", "5_17"):
        det = determinant_by_name[name]
        p, q = factor_determinants[det]
        target_poly = alexander_checks[TARGETS.index(name)]["alexander_polynomial"]
        target = [target_poly[str(i)] for i in range(max(map(int, target_poly)) + 1)]
        tested = []
        for first in generated[p][0]:
            for second in generated[q][0]:
                product_poly = polynomial_product(first, second)
                tested.append({"factor_polynomial_1": list(first), "factor_polynomial_2": list(second),
                               "product": product_poly, "matches_lift_Alexander": product_poly == target})
        assert tested and not any(x["matches_lift_Alexander"] for x in tested), (name, target, tested)
        alexander_product_exclusions.append({"name": name, "determinant": det,
                                             "factor_determinants": [p, q],
                                             "candidate_products_tested": tested,
                                             "all_candidate_products_excluded": True})

    trefoil_word = (1, -2, 3, -1, 2, -3)
    trefoil_signs = (1, 1, 1)
    assert len(closed_faces(trefoil_word, trefoil_signs)) == len(trefoil_signs) + 2
    trefoil_bracket = normalized_bracket(trefoil_word, trefoil_signs)
    mirror_bracket = normalized_bracket(trefoil_word, tuple(-s for s in trefoil_signs))
    assert mirror_bracket == {-e: c for e, c in trefoil_bracket.items()}
    trefoil_products = [
        ("trefoil#trefoil", bracket_product(trefoil_bracket, trefoil_bracket)),
        ("trefoil#mirror_trefoil", bracket_product(trefoil_bracket, mirror_bracket)),
        ("mirror_trefoil#mirror_trefoil", bracket_product(mirror_bracket, mirror_bracket)),
    ]
    bracket_exclusions = []
    for name in ("5_7", "5_421"):
        word, signs = rebuilt[name]
        lift_bracket = normalized_bracket(word, signs)
        comparisons = [{"composite_type": label,
                        "polynomial": {str(e): c for e, c in sorted(poly.items())},
                        "matches_lift": poly == lift_bracket}
                       for label, poly in trefoil_products]
        assert not any(x["matches_lift"] for x in comparisons), (name, comparisons)
        bracket_exclusions.append({"name": name,
                                   "lift_normalized_bracket": {str(e): c for e, c in sorted(lift_bracket.items())},
                                   "trefoil_bracket": {str(e): c for e, c in sorted(trefoil_bracket.items())},
                                   "mirror_trefoil_bracket": {str(e): c for e, c in sorted(mirror_bracket.items())},
                                   "tested_composites": comparisons,
                                   "all_trefoil_composites_excluded": True})
    assert determinant_by_name["5_7"] == determinant_by_name["5_421"] == 9

    direct = set(TARGETS)
    earlier = load(HERE / "verified_positive_alexander.json")
    pending = set(earlier["remaining_names"])
    assert len(pending) == 24
    endpoint_refs = verified_endpoint_map()
    fresh_nondivisible = verified_nondivisible_names()
    additional = direct & pending
    transferred = {}
    for name in sorted(pending - additional):
        row = original[name]
        refs = refs_for(name, row["endpoint_catalog_names_for_normal_component"], endpoint_refs)
        if refs & direct:
            assert name in fresh_nondivisible, f"expected established obstruction for transfer {name}"
            additional.add(name)
            transferred[name] = sorted(refs & direct)
    assert additional <= pending
    remaining = pending - additional
    if remaining:
        raise AssertionError(f"unresolved after bridge-prime transfers: {sorted(remaining)}")
    assert len(additional) == 24 and earlier["counts"]["total_covered"] + len(additional) == 1137
    result = {"verified": True,
              "direct_prime_lift_references": list(TARGETS),
              "lift_reconstruction_bindings": {name: {"source_code": original[name]["catalog_exact_code"],
                                                      "reconstructed_lift": {"word": list(rebuilt[name][0]),
                                                                              "signs": list(rebuilt[name][1])}}
                                                for name in TARGETS},
              "coloring_checks": coloring_checks,
              "alexander_checks": alexander_checks,
              "two_bridge_Alexander_table": {str(p): {"generated_from_Minkus_formula": [dict(rec) for rec in records],
                                                       "distinct_polynomials": [list(x) for x in polys]}
                                               for p, (polys, records) in generated.items()},
              "alexander_product_exclusions": alexander_product_exclusions,
              "determinant_9_bracket_exclusions": bracket_exclusions,
              "additional_planar_prime_names": sorted(additional),
              "transferred_names_and_references": transferred,
              "remaining_names": sorted(remaining),
              "counts": {"previously_covered": earlier["counts"]["total_covered"],
                         "additional": len(additional),
                         "total_covered": earlier["counts"]["total_covered"] + len(additional),
                         "remaining": len(remaining)},
              "resource_limits": caps,
              "scope": "Exact saved lift, coloring, Alexander, and bracket evidence only. Bridge-number, additivity, 2-bridge classification, and planar-transfer theorems are separate cited premises."}
    (HERE / "verified_bridge_primality.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["counts"], sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
