#!/usr/bin/env python3
"""Verify the earlier symmetry evidence, new H-curve counts, and final tables."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved-s5", action="store_true",
                        help="check archived S5 profiles instead of compiling and recomputing them")
    parser.add_argument("--knotoid-binary", type=Path,
                        help="Knoto-ID polynomial_invariant executable (or set KNOTOID_POLYNOMIAL_INVARIANT)")
    args = parser.parse_args()
    records = []
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if args.knotoid_binary:
        binary = args.knotoid_binary.expanduser().resolve()
        if not binary.is_file():
            parser.error(f"Knoto-ID executable does not exist: {binary}")
        env["KNOTOID_POLYNOMIAL_INVARIANT"] = str(binary)
    started = time.monotonic()

    def run(label, script, *arguments):
        print(f"Checking {label}...", flush=True)
        command = [sys.executable, "-B", str(ROOT / script), *map(str, arguments)]
        before = time.monotonic()
        completed = subprocess.run(command, cwd=ROOT, env=env)
        records.append({"stage": label, "script": script, "arguments": list(map(str, arguments)),
                        "returncode": completed.returncode,
                        "elapsed_seconds": round(time.monotonic() - before, 3)})
        if completed.returncode:
            result = {"status": "failed", "failed_stage": label, "stages": records}
            (ROOT / "verification_run.json").write_text(json.dumps(result, indent=2) + "\n")
            raise SystemExit(completed.returncode)

    run("earlier symmetry evidence", "baseline/verify.py")
    run("the final table reconstruction", "aggregate/build_final_aggregate.py")
    run("the 5_99 move certificate", "proofs/5_99/replay_5_99.py")
    if args.saved_s5:
        with tempfile.TemporaryDirectory(prefix="knotoid-hcurve-inputs-") as temp:
            run("both H-curve presentations for all 36 cases",
                "proofs/bit7_s5/construction/rebuild_inputs.py", "--output-dir", temp)
        run("the saved S5 profiles and displayed counts",
            "proofs/bit7_s5/full_recompute/verify_fresh_outputs.py")
    else:
        run("fresh H-curve presentations and S5 counts",
            "proofs/bit7_s5/full_recompute/run_full36.py")
    summary = json.loads((ROOT / "aggregate/final_summary.json").read_text())
    if summary["unknown_count"] != 0:
        raise SystemExit("The final table still has unknown entries")
    result = {"schema": "complete-symmetry-package-verification-v1", "status": "verified",
              "s5_mode": "saved profiles" if args.saved_s5 else "fresh enumeration",
              "elapsed_seconds": round(time.monotonic() - started, 3), "stages": records,
              "final_table_sha256": hashlib.sha256((ROOT / "aggregate/final_per_diagram.jsonl").read_bytes()).hexdigest(),
              "unknown_count": summary["unknown_count"],
              "totals": {space: data["totals"] for space, data in summary["spaces"].items()}}
    (ROOT / "verification_run.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
