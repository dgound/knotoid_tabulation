#!/usr/bin/env python3
"""Freshly construct and recompute S5 profiles for 36 source/target pairs."""
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
CASES = BASE / "cases36.json"
TARGET_AUDIT = BASE / "root_checks" / "target_profile_transform_audit.json"
OUT = HERE / "fresh_results"
TARGET_OUT = HERE / "fresh_target_results"
OUT.mkdir(exist_ok=True)
TARGET_OUT.mkdir(exist_ok=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(path):
    meta, profiles = {}, {}
    for line in path.read_text().splitlines():
        f = line.split("\t")
        if f[0] == "P":
            profiles[(tuple(f[1:6]), int(f[6]), int(f[7]))] = int(f[8])
        elif len(f) > 1:
            meta[f[0]] = f[1]
    return meta, profiles


def transformed(key):
    edge, tail, head = key
    z, a, b, c, d = edge
    return (z, d, c, b, a), head, tail


def run_profile(binary, case_id, kind, inp, out, started):
    remaining = 600 - (time.monotonic() - started)
    if remaining <= 1:
        raise TimeoutError("600 second global cap reached")
    if not inp.is_file():
        raise FileNotFoundError(inp)
    cap = min(60.0, remaining - 0.5)
    proc = subprocess.run([str(binary), "5", str(inp), str(out), str(cap), "12096000"],
                          capture_output=True, text=True, timeout=cap + 1)
    if proc.returncode not in (0, 2) or not out.is_file():
        raise RuntimeError(f"{kind} {case_id}: native profile failed ({proc.returncode}): {proc.stderr}")
    meta, profile = parse(out)
    if meta.get("status") != "complete":
        raise RuntimeError(f"{kind} {case_id}: profile status is {meta.get('status')}")
    return meta, profile


def main():
    started = time.monotonic()
    cases = json.loads(CASES.read_text())["cases"]
    alternate_ids = {r["id"] for r in json.loads(TARGET_AUDIT.read_text())["records"]
                     if r["target_input_kind"] == "alternate_safe_tietze"}
    if len(cases) != 36:
        raise RuntimeError("expected the pinned 36-case input")
    build_dir = HERE / ".build"
    build_dir.mkdir(exist_ok=True)
    binary = build_dir / "symmetric_group_profile_fresh"
    compiler = os.environ.get("CXX", "c++")
    subprocess.run([compiler, "-O3", "-std=c++17", str(HERE / "symmetric_group_profile.cpp"),
                    "-o", str(binary)], check=True, timeout=120)

    # Reconstruct all 72 presentations from the pinned extended Gauss codes,
    # independently audit them, and require exact agreement with the archived
    # serialized presentations before the native enumeration starts.
    constructor = BASE / "construction" / "rebuild_inputs.py"
    with tempfile.TemporaryDirectory(prefix="knotoid-hcurve-inputs-") as temp:
        input_dir = Path(temp)
        built = subprocess.run(["python3", str(constructor), "--output-dir", str(input_dir)],
                               check=True, text=True, capture_output=True, timeout=120)
        construction_summary = json.loads(built.stdout)
        if (construction_summary.get("status") != "complete"
                or construction_summary.get("source_case_count") != 36
                or construction_summary.get("target_case_count") != 36
                or construction_summary.get("alternate_target_count") != 12
                or construction_summary.get("exact_archived_input_matches") != 72
                or construction_summary.get("independent_audit_status") != "verified"):
            raise RuntimeError(f"input construction did not verify: {built.stdout}\n{built.stderr}")

        results = []
        source_profiles = {}
        for i, case in enumerate(cases, 1):
            ident = case["id"]
            inp = input_dir / f"{ident}.txt"
            out = OUT / f"{ident}_S5.tsv"
            meta, profile = run_profile(binary, ident, "source", inp, out, started)
            mismatch = next((k for k, v in profile.items()
                             if v != profile.get(transformed(k), 0)), None)
            mismatch_count = int(meta["revrot_profile_mismatched_keys"])
            if mismatch is None or mismatch_count <= 0:
                raise RuntimeError(f"{ident}: expected full bit-7 profile mismatch")
            source_profiles[ident] = profile
            results.append({"id": ident, "kind": "source", "status": "complete_mismatch",
                            "mismatched_keys": mismatch_count, "profile_entries": len(profile),
                            "weighted_homomorphism_count": int(meta["weighted_homomorphism_count"]),
                            "assignments_examined": int(meta["assignments_examined"]),
                            "max_rss_bytes": int(meta["max_rss_bytes"]),
                            "elapsed_seconds": float(meta["elapsed_seconds"]),
                            "result_sha256": sha(out), "input_sha256": sha(inp)})
            print(f"[{i}/36] {ident}: source mismatch ({mismatch_count} profile coordinates)", flush=True)

        for i, case in enumerate(cases, 1):
            ident = case["id"]
            suffix = "_ALT" if ident in alternate_ids else ""
            inp = input_dir / f"TARGET_{ident}{suffix}.txt"
            out = TARGET_OUT / f"TARGET_{ident}_S5.tsv"
            meta, profile = run_profile(binary, ident, "target", inp, out, started)
            expected = {transformed(k): v for k, v in source_profiles[ident].items()}
            if profile != expected:
                missing = len(expected.keys() - profile.keys())
                extra = len(profile.keys() - expected.keys())
                changed = sum(expected.get(k) != profile.get(k)
                              for k in expected.keys() & profile.keys())
                raise RuntimeError(f"{ident}: target/source permutation differs "
                                   f"(missing={missing}, extra={extra}, changed={changed})")
            results.append({"id": ident, "kind": "revrot_target", "status": "complete_permutation_match",
                            "profile_entries": len(profile),
                            "weighted_homomorphism_count": int(meta["weighted_homomorphism_count"]),
                            "assignments_examined": int(meta["assignments_examined"]),
                            "max_rss_bytes": int(meta["max_rss_bytes"]),
                            "elapsed_seconds": float(meta["elapsed_seconds"]),
                            "result_sha256": sha(out), "input_sha256": sha(inp)})
            print(f"[{i}/36] {ident}: target permutation match", flush=True)

    checked = subprocess.run(["python3", str(HERE / "verify_fresh_outputs.py")],
                             check=True, text=True, capture_output=True, timeout=120)
    (HERE / "fresh_output_verification.txt").write_text(checked.stdout)
    summary = {"schema": "fresh-s5-recomputation-v2", "status": "completed_72_presentations_for_36_pairs",
               "cases_sha256": sha(CASES), "source_sha256": sha(HERE / "symmetric_group_profile.cpp"),
               "case_count": len(cases), "presentation_count": len(results),
               "source_mismatch_count": sum(r["kind"] == "source" and r["status"] == "complete_mismatch" for r in results),
               "target_permutation_match_count": sum(r["kind"] == "revrot_target" and r["status"] == "complete_permutation_match" for r in results),
               "input_construction": construction_summary,
               "elapsed_seconds": time.monotonic() - started, "per_presentation_cap_seconds": 60,
               "global_cap_seconds": 600, "workers": 1,
               "memory_cap": "not OS-enforced; observed RSS is recorded",
               "fresh_output_verification": checked.stdout.strip(), "results": results}
    (HERE / "fresh_run_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: summary[k] for k in ("status", "case_count", "presentation_count",
                                              "source_mismatch_count", "target_permutation_match_count",
                                              "elapsed_seconds")}, indent=2))


if __name__ == "__main__":
    main()
