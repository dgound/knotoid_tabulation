#!/usr/bin/env python3
"""Freshly verify four reviewed rotation-up-to-reversion obstructions."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent
PACKAGE = BASELINE.parent
SNAP = BASELINE / "inputs/source_snapshot/up_to_reversal"
CLOSURE_EVIDENCE = SNAP / "closure_checks/independent_spherical_rotation_closure_check.json"
CLOSURE_LEDGER = SNAP / "closure_checks/reviewed_negatives.jsonl"
LINEAR_LEDGER = SNAP / "linear_screen/reviewed_negatives.jsonl"
PROVENANCE = HERE / "source_provenance.json"
PLANAR = BASELINE / "inputs/planar-through-5.json"
SPHERICAL = BASELINE / "inputs/spherical-through-6.json"
SIGNED_HEIGHT = BASELINE / "positive_basecases/sources/signed_height.py"
INVARIANTS = BASELINE / "inputs/source_snapshot/invariants"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def jsonl(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def import_signed_height():
    spec = importlib.util.spec_from_file_location("special_no_signed_height", SIGNED_HEIGHT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load the packaged signed-height helper: {SIGNED_HEIGHT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canonical_cycle(word, signs):
    labels, out_word, out_signs = {}, [], []
    for visit in word:
        old = abs(visit)
        if old not in labels:
            labels[old] = len(labels) + 1
            out_signs.append(signs[old - 1])
        out_word.append(labels[old] if visit > 0 else -labels[old])
    if len(labels) != len(signs):
        raise ValueError("closure Gauss word does not use every crossing twice")
    return out_word, out_signs


def format_cycle(word, signs):
    signs_text = "".join("+" if s in (1, "+") else "-" for s in signs)
    return " ".join(map(str, word)) + " " + signs_text


def parse_native_jones(stdout):
    prefix = "Polynomial:"
    if prefix not in stdout:
        raise ValueError(f"Knoto-ID emitted no polynomial line: {stdout!r}")
    body = stdout.split(prefix, 1)[1].strip()
    token = re.compile(r"([+-])\s*(?:(\d+)\s*\*\s*)?(A\^\((-?\d+)\)|1)")
    terms, spans = {}, []
    for match in token.finditer(body):
        sign = -1 if match.group(1) == "-" else 1
        coefficient = int(match.group(2) or 1) * sign
        exponent = int(match.group(4)) if match.group(4) is not None else 0
        terms[exponent] = terms.get(exponent, 0) + coefficient
        spans.append(match.span())
    residue = body
    for start, end in reversed(spans):
        residue = residue[:start] + residue[end:]
    if not spans or residue.strip().strip("+").strip():
        raise ValueError(f"could not parse Knoto-ID Jones polynomial: {body!r}")
    return {e: c for e, c in terms.items() if c}


def closure_checks(binary: Path):
    catalogue = json.loads(SPHERICAL.read_text())
    catalogue_rows = {r["id"]: r for r in catalogue["records"] if r.get("space") == "spherical"}
    evidence = json.loads(CLOSURE_EVIDENCE.read_text())
    records = {r["id"]: r for r in evidence["records"]}
    reviewed = {r["id"]: r for r in jsonl(CLOSURE_LEDGER)}
    sh = import_signed_height()
    results = []
    with tempfile.TemporaryDirectory(prefix="knotoid-special-closures-") as temp:
        tempdir = Path(temp)
        for ident in ("6_35", "6_39"):
            catalog = catalogue_rows[ident]
            gauss = catalog["gauss"]
            visits, signs = list(map(int, gauss["visits"])), list(gauss["signs"])
            expected_evidence = records[ident]
            source_binding = reviewed[ident]
            source_code = {"visits": visits, "signs": "".join(signs),
                           "exterior": sorted(map(int, gauss["exterior"]))}
            if (visits != expected_evidence["catalogue_gauss"]["visits"]
                    or "".join(signs) != expected_evidence["catalogue_gauss"]["signs"]
                    or source_code != source_binding["source_code"]):
                raise ValueError(f"{ident}: packaged spherical catalogue does not bind the reviewed source")
            _, _, symmetry = import_alexander_helpers()
            target_visits, target_signs, target_exterior = symmetry.transform(
                visits, "".join(signs), source_code["exterior"], len(signs), 7)
            target_code = {"visits": target_visits, "signs": target_signs,
                           "exterior": target_exterior}
            if target_code != source_binding["target_code"]:
                raise ValueError(f"{ident}: computed bit-7 image differs from reviewed target")
            paths = sh.shortest_shortcuts(visits, signs)
            selected_path = paths[0]
            path_pairs = [[arc, side] for arc, side in selected_path]
            if (path_pairs != expected_evidence["selected_shortcut_path_arc_and_sign"]
                    or len(paths) != expected_evidence["shortest_shortcut_count"]):
                raise ValueError(f"{ident}: recomputed shortest shortcut differs from reviewed geometry")
            theta_words, theta_signs = sh._theta_words(visits, signs, selected_path)
            closure_rows = {}
            for label, edges in (("over", ("zero", "plus")), ("under", ("zero", "minus"))):
                raw_word, raw_signs = sh._constituent(theta_words, theta_signs, *edges)
                cyclic_word, cyclic_signs = canonical_cycle(raw_word, raw_signs)
                gauss_line = format_cycle(cyclic_word, cyclic_signs)
                saved = expected_evidence["closures"][label]
                if gauss_line != saved["cyclic_gauss_code_for_Knoto_ID"]:
                    raise ValueError(f"{ident}/{label}: reconstructed closure Gauss code differs from evidence")
                local_input = tempdir / f"{ident}_{label}.gauss"
                local_input.write_text(gauss_line + "\n")
                command = [str(binary), "--input-format=gauss", "--closure-method=direct",
                           "--no-diagram-simplification", "--polynomial-method=recursive", str(local_input)]
                run = subprocess.run(command, text=True, capture_output=True, check=True, timeout=90)
                terms = parse_native_jones(run.stdout)
                recorded = source_binding["evidence"]["independent_recomputation"]["closures"][label]
                expected_terms = {int(e): int(c) for e, c in recorded["native_polynomial_terms_A_exponent_to_coefficient"].items()}
                helper = sh.normalized_bracket(cyclic_word, cyclic_signs)
                helper_terms = {int(e): int(c) for e, c in recorded["helper_normalized_bracket_A_exponent_to_coefficient"].items()}
                if terms != expected_terms or helper != helper_terms:
                    raise ValueError(f"{ident}/{label}: fresh closure polynomial differs from pinned values")
                if "classical Jones polynomial" not in run.stderr:
                    raise ValueError(f"{ident}/{label}: native run did not identify the classical Jones polynomial")
                closure_rows[label] = {"code": gauss_line, "native_jones_terms": {str(k): v for k, v in sorted(terms.items())},
                                       "helper_normalized_bracket_terms": {str(k): v for k, v in sorted(helper.items())},
                                       "native_stderr_confirms_classical_jones": True}
            if closure_rows["over"]["native_jones_terms"] == closure_rows["under"]["native_jones_terms"]:
                raise ValueError(f"{ident}: over and under closures have equal Jones polynomials")
            results.append({"space": "spherical", "id": ident, "bit": 7, "status": "no",
                            "method": "unequal_ordered_over_under_closure_jones",
                            "source_code": source_code,
                            "target_code": target_code,
                            "shortcut_count": len(paths), "shortcut": path_pairs,
                            "closures": closure_rows,
                            "over_under_jones_differ": True})
    return results


def import_alexander_helpers():
    sys.path.insert(0, str(INVARIANTS))
    import recompute_alexander_family as family
    import recompute_alexander_two_parameter as two_parameter
    import recompute_symmetry_screen as symmetry
    return family, two_parameter, symmetry


def full_boundary_profile(word, signs, exterior, p, s, t, family, two_parameter):
    equations, nvar, _ = two_parameter.equations(word, signs, exterior, p, s, t, False)
    faces, face_of, exterior_face, arcs = family.geometry(word, signs, exterior)
    projection = [arcs + exterior_face, arcs + face_of[0, 0], 0,
                  arcs + face_of[arcs - 1, 1], arcs - 1]
    solution = family.solve_affine(equations, nvar, p)
    if solution is None:
        return {"empty": True, "offset": [], "basis": [], "profile_dimension": None,
                "fiber_dimension": None, "ambient_dimension": len(projection)}
    point, basis = solution
    projected_point = [point[j] for j in projection]
    projected_basis = [[v[j] for j in projection] for v in basis]
    reduced, pivots = family.mod_rref(projected_basis, len(projection), p)
    offset = [x % p for x in projected_point]
    for row, pivot in zip(reduced, pivots):
        coefficient = offset[pivot]
        if coefficient:
            offset = [(x - coefficient * y) % p for x, y in zip(offset, row)]
    return {"empty": False, "offset": offset, "basis": [list(row) for row in reduced],
            "basis_pivots": pivots, "profile_dimension": len(reduced),
            "fiber_dimension": len(basis) - len(reduced), "ambient_dimension": len(projection)}


def linear_checks():
    catalogue = json.loads(PLANAR.read_text())
    catalogue_rows = {r["id"]: r for r in catalogue["records"] if r.get("space") == "planar"}
    reviewed = {r["id"]: r for r in jsonl(LINEAR_LEDGER)}
    family, two_parameter, symmetry = import_alexander_helpers()
    results = []
    for ident in ("5_541", "5_543"):
        saved = reviewed[ident]
        row = catalogue_rows[ident]
        gauss = row["gauss"]
        code_text = (" ".join(map(str, gauss["visits"])) + "|" + gauss["signs"]
                     + "|" + " ".join(map(str, sorted(gauss["exterior"]))))
        if code_text != saved["source_code"]:
            raise ValueError(f"{ident}: packaged planar catalogue does not bind the reviewed source")
        source = (list(gauss["visits"]), gauss["signs"], list(gauss["exterior"]))
        target = symmetry.transform(source[0], source[1], source[2], len(source[1]), 7)
        target_text = " ".join(map(str, target[0])) + "|" + target[1] + "|" + " ".join(map(str, target[2]))
        if target_text != saved["target_code"]:
            raise ValueError(f"{ident}: computed bit-7 target differs from reviewed target binding")
        p, s, t = (11, 1, 5)
        profile_source = full_boundary_profile(*source, p, s, t, family, two_parameter)
        profile_target = full_boundary_profile(*target, p, s, t, family, two_parameter)
        witness = family.mismatch_witness(profile_source, profile_target, p)
        comparison = saved["evidence"]["comparison"]
        expected = {k: comparison[k] for k in ("profile_g", "profile_g_xor_7", "witness")}
        if profile_source != expected["profile_g"] or profile_target != expected["profile_g_xor_7"]:
            raise ValueError(f"{ident}: fresh full-boundary profile differs from reviewed profile")
        if witness != expected["witness"] or witness is None or witness["count_a"] == witness["count_b"]:
            raise ValueError(f"{ident}: fresh full-boundary profile has no reviewed inequality witness")
        results.append({"space": "planar", "id": ident, "bit": 7, "status": "no",
                        "method": "full_boundary_alexander_shadow_F11_s1_t5",
                        "source_code": saved["source_code"], "target_code": saved["target_code"],
                        "field": p, "parameters": {"s": s, "t": t},
                        "boundary_coordinates": ["outer_region", "tail_region", "initial_arc_color",
                                                 "head_region", "final_arc_color"],
                        "profile_source": profile_source, "profile_target": profile_target,
                        "witness": witness})
    return results


def main():
    native = os.environ.get("KNOTOID_POLYNOMIAL_INVARIANT") or shutil.which("polynomial_invariant")
    if not native or not Path(native).is_file():
        raise SystemExit("set KNOTOID_POLYNOMIAL_INVARIANT to the Knoto-ID polynomial_invariant executable")
    binary = Path(native).resolve()
    provenance = json.loads(PROVENANCE.read_text())
    for source in provenance["sources"]:
        path = PACKAGE / source["packaged_path"]
        if not path.is_file() or sha(path) != source["sha256"] or path.stat().st_size != source["bytes"]:
            raise RuntimeError(f"packaged special-check source hash mismatch: {source['packaged_path']}")
    closure_rows = closure_checks(binary)
    linear_rows = linear_checks()
    bindings = closure_rows + linear_rows
    if len(bindings) != 4 or any(r["status"] != "no" or r["bit"] != 7 for r in bindings):
        raise RuntimeError("special obstruction report must bind exactly four bit-7 NO cases")
    report = {"schema": "fresh-special-bit7-obstruction-check-v1", "status": "verified",
              "case_count": len(bindings), "closure_case_count": len(closure_rows),
              "full_boundary_alexander_case_count": len(linear_rows),
              "native_tool": str(binary), "native_tool_sha256": sha(binary),
              "source_sha256": {str(p.relative_to(PACKAGE)): sha(p) for p in
                                (SPHERICAL, PLANAR, CLOSURE_EVIDENCE, CLOSURE_LEDGER,
                                 LINEAR_LEDGER, SIGNED_HEIGHT,
                                 INVARIANTS / "recompute_alexander_two_parameter.py",
                                 INVARIANTS / "recompute_alexander_family.py",
                                 INVARIANTS / "recompute_symmetry_screen.py",
                                 INVARIANTS / "pinned_solver/affine_orbit_audit.py",
                                 INVARIANTS / "pinned_solver/conversion_audit.py")},
              "bindings": [{k: r[k] for k in ("space", "id", "bit", "status", "method",
                                                "source_code", "target_code")} for r in bindings],
              "cases": bindings}
    output = HERE / "verification.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"schema": report["schema"], "status": report["status"],
                      "case_count": report["case_count"], "closure_case_count": report["closure_case_count"],
                      "full_boundary_alexander_case_count": report["full_boundary_alexander_case_count"],
                      "bindings": report["bindings"], "report": str(output)}, indent=2))


if __name__ == "__main__":
    main()
