#!/usr/bin/env python3
"""Read-only all-involution invariant audit for historical knotoid catalogues.

This script reads the historical catalogue JSON files and signed_height.py,
then writes a JSON screen. Unequal invariants certify non-equivalence; equal
invariants never certify equivalence. It does not edit either source tree.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path("/Users/dimos/Documents/GitHub/knotoid_classification_code")
HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "involution_obstructions.json"
SOURCE = ROOT / "tools/unresolved_obstructions/signed_height.py"
INPUTS = {
    "spherical": ROOT / "output/dashboard_staging/site/data/spherical-through-6.json",
    "planar": ROOT / "output/dashboard_staging/site/data/planar-through-5.json",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def poly_json(poly: dict[int, int]) -> list[list[int]]:
    return [[int(power), int(coeff)] for power, coeff in sorted(poly.items())]


def load_module():
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("signed_height_audit", SOURCE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {SOURCE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def analyze_code(module, word: list[int], signs: list[str]) -> dict:
    h = module.analyze_signed_height(word, signs)
    closures = module.ordered_closures(word, signs)
    return {
        "index_polynomial": poly_json(h["index_polynomial"]),
        "index_poly_map": h["index_polynomial"],
        "height": {
            "h_plus_lower": h["degree_positive"],
            "h_minus_lower": h["degree_negative"],
            "h_plus_upper": min(p["shortcut_plus_count"] for p in h["paths"]),
            "h_minus_upper": min(p["shortcut_minus_count"] for p in h["paths"]),
            "certified_h_plus": h["certified_h_plus"],
            "certified_h_minus": h["certified_h_minus"],
            "shortest_path_count": h["shortest_path_count"],
        },
        "ordered_closures": [poly_json(p) for p in closures],
        "closure_maps": closures,
    }


def height_conflicts(a: dict, b: dict, swap: bool) -> list[dict]:
    """Prove inequality from a certified lower bound exceeding an upper bound."""
    ah, bh = a["height"], b["height"]
    result = []
    for a_name, b_name in (("h_plus", "h_minus" if swap else "h_plus"),
                           ("h_minus", "h_plus" if swap else "h_minus")):
        a_lb, a_ub = ah[f"{a_name}_lower"], ah[f"{a_name}_upper"]
        b_lb, b_ub = bh[f"{b_name}_lower"], bh[f"{b_name}_upper"]
        if a_lb > b_ub:
            result.append({"source_component": a_name, "target_component": b_name,
                           "reason": "source_lower_bound_exceeds_target_upper_bound",
                           "source_lower": a_lb, "target_upper": b_ub})
        if b_lb > a_ub:
            result.append({"source_component": a_name, "target_component": b_name,
                           "reason": "target_lower_bound_exceeds_source_upper_bound",
                           "target_lower": b_lb, "source_upper": a_ub})
    return result


def comparison(a: dict, b: dict, xor_mask: int) -> dict:
    # Linov Proposition 4.1: mirror and reversion preserve (h+, h-);
    # symmetry and rotation swap them. Thus only the symmetry bit acts on pair.
    swap_heights = bool(xor_mask & 0b010)
    index_equal = a["index_poly_map"] == b["index_poly_map"]
    closures_equal = a["closure_maps"] == b["closure_maps"]
    conflicts = height_conflicts(a, b, swap_heights)
    ah, bh = a["height"], b["height"]
    a_exact = ah["certified_h_plus"] is not None and ah["certified_h_minus"] is not None
    b_exact = bh["certified_h_plus"] is not None and bh["certified_h_minus"] is not None
    odd_rotation_height = bool(
        xor_mask == 0b011
        and ((a_exact and (ah["certified_h_plus"] + ah["certified_h_minus"]) % 2)
             or (b_exact and (bh["certified_h_plus"] + bh["certified_h_minus"]) % 2))
    )
    return {
        "xor_mask": xor_mask,
        "xor_operation": ["id", "mir", "sym", "mir_sym", "rev", "mir_rev",
                          "sym_rev", "mir_sym_rev"][xor_mask],
        "index_polynomial_equal": index_equal,
        "ordered_closure_pair_equal": closures_equal,
        "signed_height_conflicts": conflicts,
        "odd_exact_height_excludes_rotation": odd_rotation_height,
        "obstructed": (not index_equal) or (not closures_equal) or bool(conflicts) or odd_rotation_height,
        "interpretation": "non-equivalent_by_invariant" if (
            (not index_equal) or (not closures_equal) or bool(conflicts) or odd_rotation_height
        ) else "no_obstruction_from_these_invariants",
    }


def read_inputs() -> list[dict]:
    records = []
    for space, path in INPUTS.items():
        data = json.loads(path.read_text())
        for source in data["records"]:
            g = source["gauss"]
            records.append({
                "id": source["id"],
                "space": space,
                "crossings": int(source["crossings"]),
                "word": list(g["visits"]),
                "signs": list(g["signs"]),
            })
    return records


def main() -> None:
    module = load_module()
    records = read_inputs()
    value_cache: dict[tuple[tuple[int, ...], tuple[str, ...]], dict] = {}
    out_records = []
    obstruction_counts = Counter()
    identity_obstruction_counts = Counter()
    rot_height_odd = Counter()
    exact_rot_height = Counter()

    for record in records:
        word, signs = record["word"], record["signs"]
        orbit_values = {}
        for mask, operation in enumerate(module.INVOLUTIONS):
            transformed_word, transformed_signs = module.transform_diagram(word, signs, operation)
            key = (tuple(transformed_word), tuple(transformed_signs))
            if key not in value_cache:
                value_cache[key] = analyze_code(module, transformed_word, transformed_signs)
            orbit_values[operation] = value_cache[key]

        pairwise = []
        for i in range(8):
            for j in range(i + 1, 8):
                xor = i ^ j
                item = comparison(orbit_values[module.INVOLUTIONS[i]],
                                  orbit_values[module.INVOLUTIONS[j]], xor)
                item["left_operation"] = module.INVOLUTIONS[i]
                item["right_operation"] = module.INVOLUTIONS[j]
                pairwise.append(item)
                if item["obstructed"]:
                    obstruction_counts[(record["space"], record["crossings"], xor)] += 1

        base = orbit_values["id"]
        rotation = orbit_values["mir_sym"]
        h = base["height"]
        if h["certified_h_plus"] is not None and h["certified_h_minus"] is not None:
            total_height = h["certified_h_plus"] + h["certified_h_minus"]
            exact_rot_height[record["space"]] += 1
            if total_height % 2:
                rot_height_odd[record["space"]] += 1

        id_vs = []
        for mask in range(1, 8):
            item = comparison(base, orbit_values[module.INVOLUTIONS[mask]], mask)
            item["operation"] = module.INVOLUTIONS[mask]
            id_vs.append(item)
            if item["obstructed"]:
                identity_obstruction_counts[(record["space"], record["crossings"], mask)] += 1

        out_records.append({
            "id": record["id"],
            "space": record["space"],
            "crossings": record["crossings"],
            "source_word": word,
            "source_signs": "".join(signs),
            "operations": {
                op: {
                    "index_polynomial": orbit_values[op]["index_polynomial"],
                    "ordered_closures": orbit_values[op]["ordered_closures"],
                    "signed_height": orbit_values[op]["height"],
                }
                for op in module.INVOLUTIONS
            },
            "identity_vs_operation": id_vs,
            "all_pairwise_xor_comparisons": pairwise,
            "rotatable_height_parity": {
                "height_pair_exact_from_Linov_lower_bound_and_diagram_upper_bound": (
                    h["certified_h_plus"] is not None and h["certified_h_minus"] is not None
                ),
                "certified_height": (
                    h["certified_h_plus"] + h["certified_h_minus"]
                    if h["certified_h_plus"] is not None and h["certified_h_minus"] is not None
                    else None
                ),
                "odd_height_excludes_rotatable": bool(
                    h["certified_h_plus"] is not None and h["certified_h_minus"] is not None
                    and (h["certified_h_plus"] + h["certified_h_minus"]) % 2
                ),
                "theorem": "Linov, Signed Heights of Knotoids, Corollary 4.3",
            },
        })

    counts = Counter((r["space"], r["crossings"]) for r in records)
    summary = {
        "schema": "all-involution-obstruction-screen-v1",
        "scope": "all named diagrams in public historical planar-through-5 and spherical-through-6 JSON catalogues",
        "diagram_count": len(records),
        "counts_by_space_crossings": [
            {"space": space, "crossings": crossings, "diagrams": count}
            for (space, crossings), count in sorted(counts.items())
        ],
        "cached_distinct_signed_codes": len(value_cache),
        "rotatable_exact_height_counts": dict(exact_rot_height),
        "rotatable_odd_exact_height_obstructions": dict(rot_height_odd),
        "identity_operation_obstruction_counts": [
            {"space": space, "crossings": crossings, "operation_mask": mask,
             "operation": module.INVOLUTIONS[mask], "diagrams_obstructed": count}
            for (space, crossings, mask), count in sorted(identity_obstruction_counts.items())
        ],
        "all_pairwise_xor_obstruction_counts": [
            {"space": space, "crossings": crossings, "xor_mask": mask,
             "xor_operation": module.INVOLUTIONS[mask], "pairwise_comparisons_obstructed": count}
            for (space, crossings, mask), count in sorted(obstruction_counts.items())
        ],
        "interpretation": (
            "An obstruction is a rigorous non-equivalence result from an invariant mismatch "
            "or a signed-height lower-bound/upper-bound contradiction. Matching values are "
            "not an equivalence proof. An odd exact height rules out rotatability by Linov Cor. 4.3."
        ),
        "operation_bits": {"mirror": 1, "symmetry": 2, "reversion": 4,
                           "rotation": 3, "xor_is_operation_composition": True},
        "source_pins": {
            str(Path(__file__).resolve()): sha256(Path(__file__).resolve()),
            str(SOURCE): sha256(SOURCE),
            **{str(path): sha256(path) for path in INPUTS.values()},
        },
        "records": out_records,
    }
    OUTPUT.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, indent=2))
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
