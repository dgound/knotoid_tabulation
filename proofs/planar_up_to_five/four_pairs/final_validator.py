#!/usr/bin/env python3
"""Check four-pair affine tables and theta obstruction summaries."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AFFINE = ROOT / "tmp/independent_equivalence/affine_orbit_audit.json"
UNIFIED = ROOT / "tmp/independent_equivalence/unified_theta_proof/audit_new_pairs.json"
S5 = ROOT / "tmp/independent_equivalence/independent_final_audit/s5_independent_audit.json"
S6 = ROOT / "tmp/independent_equivalence/independent_final_audit/s6_independent_audit.json"

# Values copied from the current Appendix A table. Order is id, mir, sym,
# mir sym, rev, mir rev, sym rev, mir sym rev.
TABLE = {
    "5_7": (3, (1, 1, 0), 3, (0, 0, 0, 0, 3, 0, 0, 0)),
    "5_19": (5, (0, 1, 0), 1, (0, 0, 0, 0, 1, 1, 0, 0)),
    "5_21": (5, (1, 1, 2), 1, (0, 0, 0, 0, 1, 0, 0, 0)),
    "5_24": (5, (1, 0, 1), 1, (0, 0, 0, 0, 1, 0, 0, 0)),
}
ORDER = ("id", "mir", "sym", "mirsym", "rev", "mirrev", "symrev", "mirsymrev")


def prescribed_count(record, p, triple):
    # The base entry maps field sizes directly to solve records; comparison
    # entries wrap that same map under "values" alongside metadata.
    values = record.get("values", record)
    data = values[str(p)]
    # Projected coordinates are (outer region, tail region, arc 0,
    # head region, arc 10). Sum out the two arc colors.
    return sum(mult for colors, mult in data["tuples"]
               if (colors[0], colors[1], colors[3]) == triple)


def main():
    affine = json.loads(AFFINE.read_text())
    by_pair = {row["pair"][0]: row for row in affine}
    assert set(TABLE) <= by_pair.keys()
    pair_results = []
    for name, (p, triple, expected_base, expected_images) in TABLE.items():
        row = by_pair[name]
        base_count = prescribed_count(row["base"], p, triple)
        assert base_count == expected_base, name
        got = tuple(prescribed_count(c, p, triple) for c in row["comparisons"])
        by_name = {c["involution"].replace(" ", ""): prescribed_count(c, p, triple)
                   for c in row["comparisons"]}
        assert tuple(by_name[k] for k in ORDER) == expected_images, (name, by_name)
        assert got  # Every transformed diagram has an evaluated count.
        survivors = [c["involution"].replace(" ", "") for c in row["comparisons"]
                     if all(c["matches"].values())]
        expected_survivors = ["rev", "mirrev"] if name == "5_19" else ["rev"]
        assert sorted(survivors) == sorted(expected_survivors), (name, survivors)
        pair_results.append({
            "pair": list(row["pair"]),
            "field_size_p": p,
            "prescribed_region_colors": list(triple),
            "affine_prescribed_count_base": base_count,
            "affine_prescribed_counts_by_image": {
                image: by_name[image] for image in ORDER
            },
            "affine_matching_images_before_theta": survivors,
        })

    unified = json.loads(UNIFIED.read_text())
    counts = {(str(r["label"]), bool(r["reverse"])): int(r["classes"])
              for r in unified}
    assert counts[("7", False)] == 0 and counts[("7", True)] == 1
    assert counts[("19", False)] == 2 and counts[("19", True)] == 3

    s6 = json.loads(S6.read_text())
    assert s6["counts"] == {"all_single_3_cycles": 40, "mixed": 36,
                            "representatives": 12, "block_preserving": 4}
    assert sum(r["original"]["relations"] and r["original"]["head_order"] == 24
               for r in s6["rows"]) == 1
    assert not any(r["reverse"]["relations"] and r["reverse"]["head_order"] == 24
                   for r in s6["rows"])

    s5 = json.loads(S5.read_text())
    assert s5["counts"] == {"original": 1, "reverse": 3}
    assert all(s["order20_certificate"] for s in s5["successes"])
    theta_results = [
        {"pair": ["5_7", "5_421"], "group_degree": 6, "vertex_subgroup_orders": [18, 24],
         "original_classes": counts[("7", False)], "reverse_classes": counts[("7", True)]},
        {"pair": ["5_19", "5_796"], "group_degree": 5, "vertex_subgroup_orders": [4, 20],
         "original_classes": counts[("19", False)], "reverse_classes": counts[("19", True)]},
        {"pair": ["5_21", "5_814"], "group_degree": 6, "vertex_subgroup_orders": [18, 24],
         "original_classes": 1, "reverse_classes": 0},
        {"pair": ["5_24", "5_891"], "group_degree": 5, "vertex_subgroup_orders": [4, 20],
         "original_classes": s5["counts"]["original"], "reverse_classes": s5["counts"]["reverse"]},
    ]
    assert [(r["original_classes"], r["reverse_classes"]) for r in theta_results] == [
        (0, 1), (2, 3), (1, 0), (1, 3)
    ]
    result = {
        "verified": True,
        "claim_scope": "four listed planar pairwise inequivalence proofs only; not whole classification",
        "four_pairs": pair_results,
        "theta_representation_class_counts": theta_results,
        "residual_comparisons_accounted_for_by_theta": {
            "5_19": "mirror-reverse affine match is separated by the mirror-invariant theta count 2 versus 3",
            "other three pairs": "reverse affine match is separated by the corresponding theta count",
        },
        "independent_finite_checks": {
            "s6_counts": s6["counts"],
            "s5_counts": s5["counts"],
        },
    }
    (ROOT / "four_pairs_verified.json").write_text(json.dumps(result, indent=2) + "\n")
    print("four-pair affine table and theta summaries: PASS")


if __name__ == "__main__":
    main()
