#!/usr/bin/env python3
"""Recompute closure brackets for spherical 6_35 and 6_39 rotation unknowns."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
CATALOGUE = Path("/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json")
OBSTRUCTIONS = ROOT / "symmetry_recomputation_20261201/theory/involution_obstructions.json"
SIGNED_HEIGHT = Path("/Users/dimos/Documents/GitHub/knotoid_classification_code/tools/unresolved_obstructions/signed_height.py")
KNOTOID = Path("/Users/dimos/Documents/GitHub/Knoto-ID/build-speed/src/polynomial_invariant")
KNOTOID_GIT_HEAD = "0c9779d156f8f04689edc33a47b49b4d1758ea24"
KNOTOID_SOURCES = [
    Path("/Users/dimos/Documents/GitHub/Knoto-ID/src/main.cpp"),
    Path("/Users/dimos/Documents/GitHub/Knoto-ID/src/PlanarDiagram.cpp"),
    Path("/Users/dimos/Documents/GitHub/Knoto-ID/src/PolynomialInvariant.cpp"),
]


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def import_signed_height():
    spec = importlib.util.spec_from_file_location("signed_height", SIGNED_HEIGHT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def canonical_cycle(word: list[int], signs: list[int]):
    """Relabel cyclic Gauss word in first-appearance order for Knoto-ID input."""
    crossing_map = {}
    out_word, out_signs = [], []
    for visit in word:
        old = abs(visit)
        if old not in crossing_map:
            crossing_map[old] = len(crossing_map) + 1
            out_signs.append(signs[old - 1])
        out_word.append(crossing_map[old] if visit > 0 else -crossing_map[old])
    if len(crossing_map) != len(signs):
        raise ValueError("closed Gauss word does not use every crossing twice")
    return out_word, out_signs


def fmt_gauss(word: list[int], signs: list[int]) -> str:
    return " ".join(map(str, word)) + " " + "".join("+" if s > 0 else "-" for s in signs)


def main():
    catalogue = json.loads(CATALOGUE.read_text())
    records = {r["id"]: r for r in catalogue["records"] if r["space"] == "spherical"}
    obstruction_data = json.loads(OBSTRUCTIONS.read_text())
    obstruction_records = {r["id"]: r for r in obstruction_data["records"] if r["space"] == "spherical"}
    sh = import_signed_height()
    results = []
    for diagram_id in ("6_35", "6_39"):
        record = records[diagram_id]
        old = obstruction_records[diagram_id]
        visits = list(map(int, record["gauss"]["visits"]))
        signs = list(record["gauss"]["signs"])
        catalog_identity = visits == old["source_word"] and "".join(signs) == old["source_signs"]
        if not catalog_identity:
            raise ValueError(f"catalogue/source code mismatch for {diagram_id}")

        paths = sh.shortest_shortcuts(visits, signs)
        path = paths[0]
        words, theta_signs = sh._theta_words(visits, signs, path)
        closures = {}
        for label, edges in (("over", ("zero", "plus")), ("under", ("zero", "minus"))):
            word, cross_signs = sh._constituent(words, theta_signs, *edges)
            cyc_word, cyc_signs = canonical_cycle(word, cross_signs)
            formula = sh.normalized_bracket(cyc_word, cyc_signs)
            input_line = fmt_gauss(cyc_word, cyc_signs)
            infile = OUT / f"{diagram_id}_{label}.gauss"
            infile.write_text(input_line + "\n")
            cmd = [str(KNOTOID), "--input-format=gauss", "--closure-method=direct",
                   "--no-diagram-simplification", "--polynomial-method=recursive", str(infile)]
            run = subprocess.run(cmd, text=True, capture_output=True, check=True)
            closures[label] = {
                "shortcut_closure_word_before_canonical_relabel": word,
                "shortcut_closure_crossing_signs_before_canonical_relabel": cross_signs,
                "cyclic_gauss_code_for_Knoto_ID": input_line,
                "canonical_word": cyc_word,
                "canonical_crossing_signs": cyc_signs,
                "standard_library_normalized_bracket_A": {str(k): v for k, v in formula.items()},
                "Knoto_ID_ordinary_Jones_stdout": run.stdout.strip(),
                "Knoto_ID_ordinary_Jones_stderr": run.stderr.strip(),
                "Knoto_ID_command": cmd,
            }
        results.append({
            "id": diagram_id,
            "space": "spherical",
            "catalogue_status": record.get("status"),
            "catalogue_code_exactly_matches_obstruction_input": catalog_identity,
            "catalogue_gauss": {"visits": visits, "signs": "".join(signs)},
            "shortest_shortcut_count": len(paths),
            "selected_shortcut_path_arc_and_sign": [[arc, side] for arc, side in path],
            "theta_parallel_edge_words": words,
            "theta_crossing_signs": theta_signs,
            "closure_comparison": {
                "over_equals_under_by_independent_exact_bracket": closures["over"]["standard_library_normalized_bracket_A"] == closures["under"]["standard_library_normalized_bracket_A"],
                "over_equals_under_by_native_ordinary_Jones_string": closures["over"]["Knoto_ID_ordinary_Jones_stdout"] == closures["under"]["Knoto_ID_ordinary_Jones_stdout"],
                "different_normalized_brackets_obstruct_rotation_and_reversal_rotation": closures["over"]["standard_library_normalized_bracket_A"] != closures["under"]["standard_library_normalized_bracket_A"],
                "native_ordinary_Jones_different": closures["over"]["Knoto_ID_ordinary_Jones_stdout"] != closures["under"]["Knoto_ID_ordinary_Jones_stdout"],
            },
            "closures": closures,
        })

    result = {
        "schema": "independent-spherical-rotation-closure-check-v1",
        "scope": "Only the remaining spherical rotation-up-to-reversal UNKNOWNs 6_35 and 6_39; no classification data modified.",
        "sources": {
            str(CATALOGUE): sha(CATALOGUE),
            str(OBSTRUCTIONS): sha(OBSTRUCTIONS),
            str(SIGNED_HEIGHT): sha(SIGNED_HEIGHT),
            str(KNOTOID): sha(KNOTOID),
            **{str(p): sha(p) for p in KNOTOID_SOURCES},
            "Knoto-ID_git_head": KNOTOID_GIT_HEAD,
        },
        "method": {
            "geometry": "Recompute shortest dual shortcut, construct theta parallel edges, then form the two constituent closed Gauss words with the source signed_height.py routines.",
            "bracket": "Recompute normalized bracket from closed cyclic signed Gauss words with signed_height.normalized_bracket; independently evaluate ordinary classical Jones with Knoto-ID CLI, input-format=gauss, closure-method=direct, no-diagram-simplification.",
            "interpretation": "Rotation exchanges the ordered over/under closure types; reversal preserves each closure's unoriented knot type. If the two closure Jones polynomials differ, both rotation and reversal-rotation are obstructed.",
        },
        "records": results,
        "all_four_closures_have_distinct_over_under_values": all(r["closure_comparison"]["different_normalized_brackets_obstruct_rotation_and_reversal_rotation"] and r["closure_comparison"]["native_ordinary_Jones_different"] for r in results),
    }
    out = OUT / "independent_spherical_rotation_closure_check.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"output": str(out), "all_four_different": result["all_four_closures_have_distinct_over_under_values"], "records": [{"id": r["id"], "catalogue_identity": r["catalogue_code_exactly_matches_obstruction_input"], "shortcut_count": r["shortest_shortcut_count"], "path": r["selected_shortcut_path_arc_and_sign"], "over_bracket": r["closures"]["over"]["standard_library_normalized_bracket_A"], "under_bracket": r["closures"]["under"]["standard_library_normalized_bracket_A"], "over_jones": r["closures"]["over"]["Knoto_ID_ordinary_Jones_stdout"], "under_jones": r["closures"]["under"]["Knoto_ID_ordinary_Jones_stdout"]} for r in results]}, indent=2))


if __name__ == "__main__":
    main()
