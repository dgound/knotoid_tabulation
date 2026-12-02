#!/usr/bin/env python3
"""Recheck the exact diagrams and hypotheses of the eleven knot-type basecases.

The positive conclusions also use the public results recorded in the source
note. Closure-polynomial agreement is a consistency check, not knot recognition.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(word, signs):
    labels, out, reordered = {}, [], []
    for visit in word:
        old = abs(visit)
        if old not in labels:
            labels[old] = len(labels) + 1
            reordered.append(signs[old - 1])
        out.append(labels[old] if visit > 0 else -labels[old])
    if set(labels) != set(range(1, len(signs) + 1)):
        raise ValueError("malformed signed Gauss code")
    return tuple(out), "".join(reordered)


def cyclic_matches(word, signs, target):
    return [i for i in range(len(word))
            if normalize(word[i:] + word[:i], signs) == target]


def int_poly(poly):
    return {int(k): int(v) for k, v in poly.items()}


def verify():
    pins = json.loads((HERE / "provenance.json").read_text())
    for name, pin in pins.items():
        if sha(SOURCES / name) != pin["sha256"]:
            raise ValueError(f"source hash mismatch: {name}")
    note = json.loads((SOURCES / "positive_basecases.json").read_text())
    direct = json.loads((SOURCES / "closed_gauss_mirror_checks.json").read_text())
    spec = importlib.util.spec_from_file_location("basecase_signed_height", SOURCES / "signed_height.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    catalogues = {}
    for space, name in (("plane", "planar_catalogue.tsv"), ("sphere", "spherical_catalogue.tsv")):
        with (SOURCES / name).open(newline="") as stream:
            catalogues[space] = {r["name"]: r for r in csv.DictReader(stream, delimiter="\t")}
        if sha(SOURCES / name) != note["sources"][space]["catalogue_sha256"]:
            raise ValueError(f"catalogue pin mismatch: {space}")
        if sha(SOURCES / "signed_height.py") != note["sources"][space]["helper_sha256"]:
            raise ValueError("closure helper differs from the original calculation")

    expected = {("plane", x) for x in ("3_1", "4_1", "5_1", "5_2")}
    expected |= {("sphere", x) for x in ("3_1", "4_1", "5_1", "5_2", "6_1", "6_2", "6_3")}
    if {(r["space"], r["name"]) for r in note["records"]} != expected or len(note["records"]) != 11:
        raise ValueError("unexpected knot-type basecase inventory")
    rows, positive_claims = [], []
    for record in note["records"]:
        space, ident = record["space"], record["name"]
        raw = catalogues[space][ident]
        word = [int(x) for x in raw["gc1"].split()]
        signs = raw["gc2"]
        exterior = [int(x) for x in raw["gc3"].split()]
        if (word != record["raw_gauss_visits"] or signs != record["crossing_signs"]
                or exterior != record["catalogue_external_arc_indices"] or raw["is.knottype"] != "TRUE"):
            raise ValueError(f"basecase source mismatch: {space}:{ident}")
        _, regions = helper._rotation_faces(word, list(signs))
        region_of = {port: i for i, region in enumerate(regions) for port in region}
        tail, head = region_of[(0, 0)], region_of[(len(word), 1)]
        endpoint_arcs = sorted({arc for arc, _ in regions[tail]})
        if tail != head or endpoint_arcs != record["region_check"]["computed_endpoint_face_arcs"]:
            raise ValueError(f"endpoint-region hypothesis failed: {space}:{ident}")
        if space == "plane" and endpoint_arcs != sorted(exterior):
            raise ValueError(f"planar normal-representative hypothesis failed: {ident}")
        closures = helper.ordered_closure_polynomials(word, signs)
        for which in ("over", "under"):
            previous = record["over_under_closure_checks"][which]
            if (closures[which] != int_poly(previous["computed_exponent_coefficients"])
                    or closures[which] != int_poly(previous["catalogue_exponent_coefficients"])):
                raise ValueError(f"closure-polynomial inconsistency: {space}:{ident}:{which}")
        for operation in ("rotation", "mirror"):
            conclusion = record.get(operation + "_conclusion", {})
            if conclusion.get("yes"):
                if not conclusion.get("basis"):
                    raise ValueError("missing mathematical basis")
                positive_claims.append({"space": {"plane": "planar", "sphere": "spherical"}[space],
                                        "id": ident, "operation": operation,
                                        "basis": conclusion["basis"]})
        rows.append({"space": space, "id": ident, "endpoint_region_arcs": endpoint_arcs,
                     "source_bound": True, "endpoint_hypothesis_checked": True,
                     "closure_consistency_checked": True})

    # Preserve the original limited conclusions of the direct cyclic-code check.
    direct_rows = []
    for record in direct["cases"]:
        raw = catalogues[record["space"]][record["name"]]
        word, signs = [int(x) for x in raw["gc1"].split()], raw["gc2"]
        target = normalize(word, signs)
        flipped = "".join("-" if s == "+" else "+" for s in signs)
        matches = {
            "mirror_comparison": cyclic_matches([-x for x in word], flipped, target),
            "symmetry_comparison": cyclic_matches(word, flipped, target),
            "reversal_comparison": cyclic_matches(list(reversed(word)), signs, target),
        }
        for name, shifts in matches.items():
            if shifts != record[name]["matching_cyclic_shifts_zero_based"]:
                raise ValueError(f"cyclic-code mismatch: {record['space']}:{record['name']}:{name}")
        direct_rows.append({"space": record["space"], "id": record["name"], "matches": matches})
    if len(positive_claims) != 14 or len(direct_rows) != 3:
        raise ValueError("unexpected number of positive claims or cyclic-code checks")
    result = {"schema": "portable-knot-type-basecase-verification-v1", "status": "verified",
              "diagrams": 11, "positive_operation_claims": 14, "closure_checks": 22,
              "direct_cyclic_code_cases": 3, "rows": rows, "claims": positive_claims,
              "cyclic_code_results": direct_rows,
              "mathematical_premises": note["public_theorem_sources"],
              "limitations": note["limitations"],
              "interpretation": "Fresh source, endpoint-region and closure checks validate the stated hypotheses. Positive symmetry conclusions also use the recorded public results and named classical catalogue identification; polynomial equality is not used to recognize knots."}
    (HERE / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    result = verify()
    print(json.dumps({k: result[k] for k in ("status", "diagrams", "positive_operation_claims", "closure_checks", "direct_cyclic_code_cases", "claims")}, indent=2))
