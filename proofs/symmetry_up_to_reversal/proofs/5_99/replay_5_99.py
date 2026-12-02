#!/usr/bin/env python3
"""Replay and bind the packaged 59-move planar 5_99 certificate."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_code(text):
    visits, signs, exterior = text.split("|")
    return {"visits": [int(x) for x in visits.split(",")],
            "signs": signs,
            "exterior": [int(x) for x in exterior.split(",") if x]}


def transform_bit7(code):
    """Apply reversal followed by rotation and first-appearance relabeling."""
    visits = list(reversed(code["visits"]))
    n = len(code["signs"])
    exterior = [2 * n - x for x in code["exterior"]]
    visits = [-x for x in visits]
    signs = code["signs"]
    labels, new_visits, new_signs = {}, [], [""] * n
    for visit in visits:
        label = abs(visit)
        if label not in labels:
            labels[label] = len(labels) + 1
            new_signs[labels[label] - 1] = signs[label - 1]
        new_visits.append(labels[label] if visit > 0 else -labels[label])
    return {"visits": new_visits, "signs": "".join(new_signs), "exterior": sorted(exterior)}


def trace_code(value):
    return {"visits": value[0], "signs": "".join("+" if x == 1 else "-" for x in value[1]),
            "exterior": value[2]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verifier", type=Path,
                        help="optional existing gauss_connect executable; default uses the vendored Python verifier")
    args = parser.parse_args()

    certificate = HERE / "fixed_point_depth59_certificate.tsv"
    manifest = HERE / "fixed_point_depth59_manifest.tsv"
    trace_path = HERE / "fixed_point_depth59_reverse_replay.jsonl"
    provenance = json.loads((HERE / "independent_replay_audit.json").read_text())
    root = json.loads((HERE / "root_symmetry_verification.json").read_text())

    # Verify all vendored sources and the saved trace against the independent audit pins.
    pinned_files = {
        "certificate": (certificate, provenance["files"]["certificate"]["sha256"]),
        "provenance": (HERE / "fixed_point_depth59_provenance.json", provenance["files"]["provenance"]["sha256"]),
        "replay_trace": (trace_path, provenance["files"]["replay_trace"]["sha256"]),
        "verifier": (HERE / "localvendor/tools/gauss_rules/verify.py", provenance["files"]["independent_verifier"]["sha256"]),
        "rotation_system_model": (HERE / "localvendor/tools/knotoid_plot/model.py", provenance["files"]["rotation_system_model"]["sha256"]),
        "involution_helper": (HERE / "localvendor/tools/lower_crossing/polynomials.py", provenance["files"]["existing_involution_helper"]["sha256"]),
    }
    for name, (path, expected) in pinned_files.items():
        actual = sha(path)
        if actual != expected:
            raise SystemExit(f"{name} SHA-256 mismatch: {actual} != {expected}")
    if sha(certificate) != root["certificate_sha256"] or sha(manifest) != root["manifest_sha256"]:
        raise SystemExit("certificate or manifest SHA-256 differs from the root verification")

    source = parse_code(root["source"])
    fixed = parse_code(root["fixed_diagram"])
    if root["reverse_rotation_image"] != root["fixed_diagram"] or transform_bit7(fixed) != fixed:
        raise SystemExit("the saved fixed diagram is not exactly fixed by bit 7")

    header = certificate.read_text().splitlines()[0].split("\t")
    if (header[:3] != ["connected-planar-oriented-v1", "saved_fixed_point_depth59_candidate", "identity"]
            or header[3] != root["fixed_diagram"] or header[4] != root["fixed_diagram"] or header[5] != "59"):
        raise SystemExit("certificate header does not bind the saved fixed-point endpoint")
    manifest_row = manifest.read_text().splitlines()[0].split("\t")
    if manifest_row != ["saved_fixed_point_depth59_candidate", root["source"], root["fixed_diagram"]]:
        raise SystemExit("manifest does not bind source 5_99 to the fixed endpoint")

    trace = json.loads(trace_path.read_text().splitlines()[0])
    if (trace.get("schema") != "gauss-move-trace-v1" or trace.get("input") != [fixed["visits"],
            [1 if c == "+" else -1 for c in fixed["signs"]], fixed["exterior"]]
            or trace.get("terminal") != [source["visits"], [1 if c == "+" else -1 for c in source["signs"]],
                                           source["exterior"]]
            or len(trace.get("steps", [])) != 59):
        raise SystemExit("reversed replay trace does not bind fixed diagram back to planar 5_99")

    # Bind source and transformed target to the packaged final aggregate and catalogue.
    catalog = json.loads((HERE.parents[1] / "inputs/planar-through-5.json").read_text())
    catalog_record = next(r for r in catalog["records"] if r["id"] == "5_99")
    if catalog_record["gauss"] != {"visits": source["visits"], "signs": source["signs"], "exterior": source["exterior"]}:
        raise SystemExit("the saved source does not match the catalogue row for 5_99")
    aggregate_dir = HERE.parents[1] / "aggregate"
    final_summary = json.loads((aggregate_dir / "final_summary.json").read_text())
    if final_summary["provenance"]["5_99_independent_replay_audit_sha256"] != sha(HERE / "independent_replay_audit.json"):
        raise SystemExit("independent replay audit differs from the aggregate's provenance pin")
    final_rows = (aggregate_dir / "final_per_diagram.jsonl").read_text().splitlines()
    final = next(json.loads(line) for line in final_rows if '"id":"5_99"' in line and '"space":"planar"' in line)
    bit7 = next(op for op in final["operations"]["rotation_up_to_reversal"] if op["bit"] == 7)
    if bit7["target_code"] != transform_bit7(source) or final["rotation_up_to_reversal"] != "yes":
        raise SystemExit("final aggregate source/bit-7 target binding is inconsistent")

    if args.verifier:
        command = [str(args.verifier.resolve()), "--verify", "--oriented", str(manifest),
                   "saved_fixed_point_depth59_candidate", str(certificate)]
        env = None
    else:
        command = [sys.executable, "-B", "-m", "tools.gauss_rules.verify", trace_path.name,
                   "--output", str(HERE / "independent_replay_verification.json")]
        env = os.environ.copy()
        env["PYTHONPATH"] = str(HERE / "localvendor")
    result = subprocess.run(command, check=True, cwd=HERE, env=env, text=True, capture_output=True)

    if args.verifier:
        expected = "verified-oriented-v1\tsaved_fixed_point_depth59_candidate\tidentity\t59"
        if result.stdout.strip() != expected:
            raise SystemExit(f"unexpected native verifier output: {result.stdout!r}")
        replay_summary = {"status": "verified", "steps": 59, "mode": "optional Rust verifier"}
    else:
        report = json.loads((HERE / "independent_replay_verification.json").read_text())
        if (report["status"] != "complete" or report["input_sha256"] != provenance["files"]["replay_trace"]["sha256"]
                or report["counts"] != {"verified": 1, "inconclusive": 0, "failed": 0}
                or report["rows"][0]["steps"] != 59 or report["rows"][0]["target_transform"] != "identity"):
            raise SystemExit("vendored Python replay did not verify exactly one 59-move path")
        replay_summary = {"status": "verified", "steps": 59, "verified": 1, "failed": 0,
                          "inconclusive": 0, "mode": "vendored independent Python verifier",
                          "verification_report_sha256": sha(HERE / "independent_replay_verification.json")}

    summary = {"schema": "planar-5_99-replay-package-check-v1", "conclusion": "5_99 is rotatable up to reversal",
               "source_5_99": root["source"], "bit7_target": bit7["target_code"],
               "fixed_diagram": root["fixed_diagram"], "fixed_under_bit7": True,
               "saved_path_length": 59, "saved_path_replayed_from_fixed_to_source": True,
               "replay": replay_summary,
               "verified_sha256": {name: expected for name, (_, expected) in pinned_files.items()}}
    (HERE / "replay_package_check.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
