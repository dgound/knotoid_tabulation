#!/usr/bin/env python3
"""Compare saved fresh S5 profiles and check the note's five-type table."""
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROOFS = HERE.parents[1]
CASES = json.loads((HERE.parent / "cases36.json").read_text())["cases"]
NOTE_CALC = PROOFS / "hcurve_note/standalone_note_20261202/calculations"
REFERENCE = NOTE_CALC / "verification/s5/results"
GROUPING = json.loads((NOTE_CALC / "grouping.json").read_text())
TARGET_REFERENCE = HERE.parent / "root_checks/target_profiles"
TARGET_AUDIT = json.loads((HERE.parent / "root_checks/target_profile_transform_audit.json").read_text())


def parse(path):
    meta, profiles = {}, {}
    for line in path.read_text().splitlines():
        f = line.split("\t")
        if f[0] == "P":
            profiles[(tuple(f[1:6]), int(f[6]), int(f[7]))] = int(f[8])
        elif len(f) > 1:
            meta[f[0]] = f[1]
    return meta, profiles


def reverse_key(key):
    edge, tail, head = key
    z, a, b, c, d = edge
    return ((z, d, c, b, a), head, tail)


def target_reference_path(ident):
    record = next(r for r in TARGET_AUDIT["records"] if r["id"] == ident)
    suffix = "_ALT" if record["target_input_kind"] == "alternate_safe_tietze" else ""
    return TARGET_REFERENCE / f"TARGET_{ident}_S5{suffix}.tsv"


def marginalize(profile):
    source, reverse = defaultdict(int), defaultdict(int)
    for key, count in profile.items():
        edge = key[0]
        source[edge] += count
        reverse[reverse_key(key)[0]] += count
    return source, reverse


def main():
    profiles, comparison, target_comparison = {}, {}, {}
    for case in CASES:
        ident = case["id"]
        fresh_path = HERE / "fresh_results" / f"{ident}_S5.tsv"
        reference_path = REFERENCE / f"{ident}_S5.tsv"
        fresh_meta, fresh = parse(fresh_path)
        _, reference = parse(reference_path)
        if fresh_meta.get("status") != "complete":
            raise AssertionError(f"{ident}: fresh profile not complete")
        if fresh != reference:
            missing = len(reference.keys() - fresh.keys())
            extra = len(fresh.keys() - reference.keys())
            changed = sum(fresh.get(k) != reference.get(k) for k in fresh.keys() & reference.keys())
            raise AssertionError(f"{ident}: full profile differs from reference (missing={missing}, extra={extra}, changed={changed})")
        profiles[ident] = fresh
        source, reverse = marginalize(fresh)
        mismatches = [key for key in source.keys() | reverse.keys() if source.get(key, 0) != reverse.get(key, 0)]
        if not mismatches:
            raise AssertionError(f"{ident}: five-cycle-type marginal has no bit-7 mismatch")
        comparison[ident] = {"reference_profile_exact": True, "profile_entries": len(fresh),
                             "five_type_mismatched_tuples": len(mismatches)}

        # The generated target is the actual extended-Gauss-code revrot image.
        # Its complete profile must be the source profile under the standard
        # permutation (z,a,b,c,d,t,h) -> (z,d,c,b,a,h,t), and must agree with
        # the independently archived target enumeration.
        target_path = HERE / "fresh_target_results" / f"TARGET_{ident}_S5.tsv"
        target_meta, target = parse(target_path)
        _, target_reference = parse(target_reference_path(ident))
        expected_target = {reverse_key(k): v for k, v in fresh.items()}
        if target_meta.get("status") != "complete":
            raise AssertionError(f"{ident}: fresh target profile not complete")
        if target != expected_target:
            missing = len(expected_target.keys() - target.keys())
            extra = len(target.keys() - expected_target.keys())
            changed = sum(expected_target.get(k) != target.get(k)
                          for k in expected_target.keys() & target.keys())
            raise AssertionError(f"{ident}: target profile is not the source permutation "
                                 f"(missing={missing}, extra={extra}, changed={changed})")
        if target != target_reference:
            missing = len(target_reference.keys() - target.keys())
            extra = len(target.keys() - target_reference.keys())
            changed = sum(target_reference.get(k) != target.get(k)
                          for k in target_reference.keys() & target.keys())
            raise AssertionError(f"{ident}: target profile differs from saved target reference "
                                 f"(missing={missing}, extra={extra}, changed={changed})")
        target_comparison[ident] = {"source_permutation_exact": True,
                                    "saved_target_reference_exact": True,
                                    "profile_entries": len(target)}

    # Check the displayed worked 4_80 separator after summing over peripheral orders.
    worked = tuple(GROUPING["worked_4_80_exact_condition"]["cycle_types"])
    source, reverse = marginalize(profiles["4_80"])
    worked_counts = (source.get(worked, 0), reverse.get(worked, 0))
    expected_worked = (GROUPING["worked_4_80_exact_condition"]["source_count"],
                       GROUPING["worked_4_80_exact_condition"]["reverse_count"])
    if worked_counts != expected_worked or worked_counts[0] == worked_counts[1]:
        raise AssertionError(f"4_80 displayed separator mismatch: {worked_counts} != {expected_worked}")

    # Recompute every selected marginal condition for all cases, then verify the
    # disjoint first-separator assignments and source-minus-reverse row groups.
    covered = set()
    for selected in GROUPING["selected_conditions"]:
        condition = selected["condition"]
        indexes = tuple(int(i) for i in condition)
        values = tuple(condition[str(i)] for i in indexes)
        separated = set()
        pairs = {}
        for ident, profile in profiles.items():
            source, reverse = marginalize(profile)

            def count_matching(counts):
                return sum(n for edge, n in counts.items()
                           if all(edge[i] == value for i, value in zip(indexes, values)))

            pair = count_matching(source), count_matching(reverse)
            saved = GROUPING["cases"][ident][selected["condition_id"]]
            if pair != (saved["source_count"], saved["reverse_count"]):
                raise AssertionError(f"{ident}/{selected['condition_id']}: grouped marginal {pair} != saved counts")
            pairs[ident] = pair
            if pair[0] != pair[1]:
                separated.add(ident)
        if separated != set(selected["separated_case_ids"]):
            raise AssertionError(f"{selected['condition_id']}: separated cases differ")
        covered.update(separated)

    # The manuscript's disjoint table excludes 4_80, handled separately above.
    assignment = GROUPING["disjoint_remaining35_assignment"]
    expected_ids = set(GROUPING["note_scope_case_ids"])
    if set(assignment) != expected_ids or "4_80" in assignment or len(expected_ids) != 35:
        raise AssertionError("disjoint table case inventory is inconsistent")
    groups = defaultdict(set)
    for ident, assigned in assignment.items():
        condition_id = assigned["condition_id"]
        selected = next(x for x in GROUPING["selected_conditions"] if x["condition_id"] == condition_id)
        condition = selected["condition"]
        indexes = tuple(int(i) for i in condition)
        values = tuple(condition[str(i)] for i in indexes)
        source, reverse = marginalize(profiles[ident])

        def count_matching(counts):
            return sum(n for edge, n in counts.items()
                       if all(edge[i] == value for i, value in zip(indexes, values)))

        pair = count_matching(source), count_matching(reverse)
        difference = pair[0] - pair[1]
        if (pair[0] != assigned["source_count"] or pair[1] != assigned["reverse_count"]
                or difference != assigned["difference"] or difference == 0):
            raise AssertionError(f"{ident}: disjoint table assignment mismatch")
        groups[(condition_id, difference)].add(ident)
    actual_groups = {(g["condition_id"], g["source_minus_reverse"]): set(g["case_ids"])
                     for g in GROUPING["disjoint_remaining35_groups"]}
    if dict(groups) != actual_groups:
        raise AssertionError("displayed disjoint table groups differ from fresh profile marginals")
    if set().union(*groups.values()) != expected_ids:
        raise AssertionError("disjoint table does not cover its 35 cases exactly")

    result = {"schema": "fresh-profile-full-reference-and-five-type-check-v2",
              "status": "verified", "case_count": len(profiles), "presentation_count": 72,
              "exact_full_profile_matches": 36,
              "exact_target_permutation_matches": len(target_comparison),
              "exact_saved_target_reference_matches": len(target_comparison),
              "five_type_marginal_obstructions": 36, "worked_4_80_counts": list(worked_counts),
              "disjoint_table_cases": 35, "disjoint_group_count": len(actual_groups),
              "grouped_table_matches_grouping_json": True, "cases": comparison,
              "target_cases": target_comparison}
    path = HERE / "fresh_output_verification.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    summary_path = HERE / "fresh_run_summary.json"
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text())
        summary["fresh_profile_verification"] = {
            "status": result["status"],
            "exact_full_profile_matches": result["exact_full_profile_matches"],
            "exact_target_permutation_matches": result["exact_target_permutation_matches"],
            "exact_saved_target_reference_matches": result["exact_saved_target_reference_matches"],
            "five_type_marginal_obstructions": result["five_type_marginal_obstructions"],
            "worked_4_80_counts": result["worked_4_80_counts"],
            "disjoint_table_cases": result["disjoint_table_cases"],
            "disjoint_group_count": result["disjoint_group_count"],
        }
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("status", "exact_full_profile_matches",
                                             "exact_target_permutation_matches",
                                             "exact_saved_target_reference_matches",
                                             "five_type_marginal_obstructions", "worked_4_80_counts",
                                             "disjoint_table_cases", "disjoint_group_count")}, indent=2))


if __name__ == "__main__":
    main()
