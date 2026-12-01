#!/usr/bin/env python3
"""Compare a spherical consolidation report with named catalogue diagrams.

Matching uses only independently normalized signed Gauss words and the eight
permitted symmetries. Arrow-polynomial keys are deliberately ignored: equality
of an invariant is not treated as diagram equivalence.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


def parse_code(visits: str, signs: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    if visits.strip() in ("", "empty_diagram"):
        crossing_word: list[int] = []
    else:
        crossing_word = [int(x) for x in visits.split()]
    sign_word = [1 if x == "+" else -1 if x == "-" else 0 for x in signs]
    if any(x == 0 for x in sign_word) or len(crossing_word) != 2 * len(sign_word):
        raise ValueError(f"invalid signed Gauss word: {visits!r} / {signs!r}")
    labels = {abs(x) for x in crossing_word}
    if labels != set(range(1, len(sign_word) + 1)):
        raise ValueError(f"crossing labels are not contiguous: {visits!r}")
    for label in labels:
        pair = [x for x in crossing_word if abs(x) == label]
        if len(pair) != 2 or pair[0] * pair[1] >= 0:
            raise ValueError(f"crossing {label} must occur once over and once under")
    return tuple(crossing_word), tuple(sign_word)


def renumber(word: tuple[int, ...], signs: tuple[int, ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    mapping: dict[int, int] = {}
    out_signs: list[int] = []
    out: list[int] = []
    for visit in word:
        old = abs(visit)
        if old not in mapping:
            mapping[old] = len(mapping) + 1
            out_signs.append(signs[old - 1])
        new = mapping[old]
        out.append(new if visit > 0 else -new)
    return tuple(out), tuple(out_signs)


def change_sign(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    word, signs = code
    return word, tuple(-x for x in signs)


def mirror(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    word, signs = code
    return tuple(-x for x in word), tuple(-x for x in signs)


def mir_sym(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    word, signs = code
    return tuple(-x for x in word), signs


def reverse_direction(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    word, signs = code
    return renumber(tuple(reversed(word)), signs)


def all_eight(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[tuple[int, ...], tuple[int, ...]], ...]:
    base = renumber(*code)
    m = mirror(base)
    r = reverse_direction(base)
    rm = reverse_direction(m)
    s = change_sign(base)
    ms = mir_sym(base)
    return tuple(renumber(*image) for image in (base, m, r, rm, s, reverse_direction(s), ms, reverse_direction(ms)))


def orbit_key(code: tuple[tuple[int, ...], tuple[int, ...]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    return min(all_eight(code))


def fmt_code(code: tuple[tuple[int, ...], tuple[int, ...]]) -> str:
    word, signs = code
    return f"{' '.join(map(str, word)) if word else 'empty_diagram'} / {''.join('+' if x > 0 else '-' for x in signs)}"


def read_targets(path: Path) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    out = []
    with path.open(newline="", encoding="utf-8") as f:
        rows = csv.DictReader(f, delimiter="\t")
        if rows.fieldnames != ["id", "visits", "signs", "aux_tail_arcs"]:
            raise ValueError(f"unexpected targets header: {rows.fieldnames}")
        for lineno, row in enumerate(rows, 2):
            try:
                out.append(parse_code(row["visits"], row["signs"]))
            except Exception as e:
                raise ValueError(f"{path}:{lineno}: {e}") from e
    return out


def unescape_field(value: str) -> str:
    return value.replace("\\t", "\t").replace("\\n", "\n").replace("\\r", "\r").replace("\\\\", "\\")


def representative_code(value: str, anchor_row: int, targets: list[tuple[tuple[int, ...], tuple[int, ...]]]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    fields = unescape_field(value).split("\t")
    if len(fields) == 3:
        return parse_code(fields[0], fields[1])
    if len(fields) != 1 or not 1 <= anchor_row <= len(targets):
        raise ValueError(f"invalid representative code field or anchor row: {value!r}, {anchor_row}")
    anchor = targets[anchor_row - 1]
    visits = () if fields[0] in ("", "empty_diagram") else tuple(int(x) for x in fields[0].split())
    if visits != anchor[0]:
        raise ValueError(f"representative visits do not match anchor target row {anchor_row}: {value!r}")
    return anchor


def read_report(path: Path, targets: list[tuple[tuple[int, ...], tuple[int, ...]]]) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = csv.reader(f, delimiter="\t")
        header = None
        for row in rows:
            if row and row[0] == "class":
                header = row
                break
        if header is None:
            raise ValueError(f"no class header in {path}")
        required = ["class", "leader_row", "status", "minimum_crossings", "member_rows", "representative_anchor_row", "representative_gauss_code"]
        if any(x not in header for x in required):
            raise ValueError(f"missing required report columns: {required}")
        ix = {name: header.index(name) for name in required}
        classes = []
        seen_rows: set[int] = set()
        for line_no, row in enumerate(rows, 1):
            if not row:
                continue
            if not row[0].isdigit():
                break
            if len(row) != len(header):
                raise ValueError(f"report row {line_no} has {len(row)} columns, expected {len(header)}")
            members = [int(x) for x in row[ix["member_rows"]].split(",") if x]
            if not members:
                raise ValueError(f"report class {row[ix['class']]} has no member_rows")
            for member in members:
                if member < 1 or member > len(targets):
                    raise ValueError(f"report member row {member} outside targets 1..{len(targets)}")
                if member in seen_rows:
                    raise ValueError(f"target row {member} occurs in multiple classes")
                seen_rows.add(member)
            classes.append({
                "class_id": int(row[ix["class"]]),
                "leader_row": int(row[ix["leader_row"]]),
                "status": row[ix["status"]],
                "member_rows": members,
                "representative": representative_code(row[ix["representative_gauss_code"]], int(row[ix["representative_anchor_row"]]), targets),
            })
    if len(seen_rows) != len(targets):
        missing = sorted(set(range(1, len(targets) + 1)) - seen_rows)
        raise ValueError(f"consolidation report covers {len(seen_rows)}/{len(targets)} targets; missing rows {missing[:20]}")
    return classes


def read_reference(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    records = data.get("records") if isinstance(data, dict) else None
    if not isinstance(records, list):
        raise ValueError("reference JSON must contain a records array")
    out = []
    seen_names: set[str] = set()
    seen_orbits: dict[tuple[tuple[int, ...], tuple[int, ...]], str] = {}
    for i, item in enumerate(records):
        name = item.get("id") or item.get("name")
        gauss = item.get("gauss") or {}
        if not name or not isinstance(gauss.get("visits"), list) or not isinstance(gauss.get("signs"), str):
            raise ValueError(f"reference record {i} lacks id/name or signed Gauss code")
        code = parse_code(" ".join(map(str, gauss["visits"])), gauss["signs"])
        name = str(name)
        key = orbit_key(code)
        if name in seen_names:
            raise ValueError(f"duplicate named reference: {name}")
        if key in seen_orbits:
            raise ValueError(f"references {seen_orbits[key]} and {name} have the same spherical orbit")
        seen_names.add(name)
        seen_orbits[key] = name
        out.append({"name": name, "code": code, "orbit_key": key})
    return out


def compare(report: Path, targets_path: Path, reference_path: Path) -> dict[str, Any]:
    targets = read_targets(targets_path)
    classes = read_report(report, targets)
    refs = read_reference(reference_path)

    target_by_orbit: dict[tuple[Any, ...], list[int]] = defaultdict(list)
    for row_no, code in enumerate(targets, 1):
        target_by_orbit[orbit_key(code)].append(row_no)
    row_to_class: dict[int, dict[str, Any]] = {
        row_no: cls for cls in classes for row_no in cls["member_rows"]
    }
    ref_components: dict[int, list[dict[str, Any]]] = defaultdict(list)
    ref_matches = []
    for ref in refs:
        matches = target_by_orbit.get(ref["orbit_key"], [])
        if not matches:
            raise ValueError(f"missing named reference {ref['name']} in target source rows")
        mapped_classes = {row_to_class[row]["class_id"] for row in matches}
        if len(mapped_classes) != 1:
            raise ValueError(f"ambiguous named reference {ref['name']}: matching rows map to classes {sorted(mapped_classes)}")
        class_id = next(iter(mapped_classes))
        ref_components[class_id].append(ref)
        ref_matches.append({"name": ref["name"], "class_id": class_id, "matched_target_rows": matches})

    class_by_id = {c["class_id"]: c for c in classes}
    if len(class_by_id) != len(classes):
        raise ValueError("consolidation report contains duplicate class IDs")
    for class_id, names in ref_components.items():
        cls = class_by_id[class_id]
        if cls["status"] == "composite":
            raise ValueError(f"named reference(s) {[x['name'] for x in names]} map to composite class {class_id}")
        if not cls["representative"][0]:
            raise ValueError(f"named reference(s) {[x['name'] for x in names]} map to trivial class {class_id}")
    for class_id, names in ref_components.items():
        distinct_names = sorted({x["name"] for x in names})
        if len(distinct_names) > 1:
            raise ValueError(f"distinct named references {distinct_names} land in class {class_id}")

    trivial = [c for c in classes if not c["representative"][0]]
    composites = [c for c in classes if c["status"] == "composite"]
    nonempty_noncomposite = [c for c in classes if c["representative"][0] and c["status"] != "composite"]
    missing_refs = [c for c in nonempty_noncomposite if c["class_id"] not in ref_components]
    representative_differences = []
    for class_id, values in ref_components.items():
        cls = class_by_id[class_id]
        ref = values[0]
        if orbit_key(cls["representative"]) != ref["orbit_key"]:
            representative_differences.append({
                "class_id": class_id,
                "name": ref["name"],
                "reference_code": fmt_code(ref["code"]),
                "representative_code": fmt_code(cls["representative"]),
            })

    exact_one_each = all(len(ref_components.get(c["class_id"], [])) == 1 for c in nonempty_noncomposite)
    return {
        "schema": "spherical-catalogue-comparison-v1",
        "meaning": "Exact signed-word matching under all eight spherical symmetries; component membership is taken from the saved-search consolidation report. This does not prove isotopy for computationally connected rows.",
        "reference_count": len(refs),
        "reference_components": len(ref_components),
        "consolidated_components": len(classes),
        "nonempty_noncomposite_components": len(nonempty_noncomposite),
        "nonempty_noncomposite_components_without_reference": [
            {"class_id": c["class_id"], "status": c["status"], "member_rows": c["member_rows"], "representative_code": fmt_code(c["representative"])}
            for c in missing_refs
        ],
        "composite_components": [
            {"class_id": c["class_id"], "member_rows": c["member_rows"], "representative_code": fmt_code(c["representative"])}
            for c in composites
        ],
        "trivial_components": [
            {"class_id": c["class_id"], "status": c["status"], "member_rows": c["member_rows"]}
            for c in trivial
        ],
        "every_nonempty_noncomposite_component_contains_exactly_one_reference": exact_one_each,
        "completion_check": {
            "all_named_references_mapped": len(ref_components) == len(refs),
            "every_nonempty_noncomposite_component_has_exactly_one_reference": exact_one_each,
            "complete_under_named_catalogue_check": len(ref_components) == len(refs) and exact_one_each,
            "unmatched_nonempty_noncomposite_components": len(missing_refs),
        },
        "final_representative_differences_from_reference_orbit": representative_differences,
        "reference_matches": ref_matches,
        "invariant_values_used_for_matching": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("consolidation_report", type=Path)
    parser.add_argument("targets_tsv", type=Path)
    parser.add_argument("reference_json", type=Path)
    parser.add_argument("--output", type=Path, help="write JSON result to this path (stdout if omitted)")
    args = parser.parse_args()
    try:
        result = compare(args.consolidation_report, args.targets_tsv, args.reference_json)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
    except Exception as e:
        parser.error(str(e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
