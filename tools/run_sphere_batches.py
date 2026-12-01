#!/usr/bin/env python3
"""Resume spherical classification in bounded batches and archive each result."""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def labels(path: Path) -> dict[str, int]:
    counts: collections.Counter[str] = collections.Counter()
    allowed = {"prime", "candidate_prime", "composite", "not_prime"}
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            fields = line.rstrip("\r\n").split("\t")
            if len(fields) not in (3, 5):
                raise ValueError(f"classified TSV row {line_no} has {len(fields)} columns, expected 3 or 5")
            label = fields[-1]
            if label not in allowed:
                raise ValueError(f"classified TSV row {line_no} has unexpected label {label!r}")
            counts[label] += 1
    return dict(sorted(counts.items()))


def validate_batch_parameters(start_round: int, additional_rounds: int, batch_size: int) -> None:
    if batch_size <= 0:
        raise ValueError("batch size must be positive")
    if start_round < 0 or additional_rounds < 0:
        raise ValueError("start round and additional rounds must be nonnegative")
    if start_round % batch_size or additional_rounds % batch_size:
        raise ValueError("start round and additional rounds must be divisible by batch size")


def input_rows(path: Path) -> int:
    with path.open(encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


def target_rows(path: Path) -> int:
    with path.open(encoding="utf-8") as f:
        lines = sum(1 for line in f if line.strip())
    if lines == 0:
        raise ValueError(f"target TSV is empty: {path}")
    return lines - 1


def validate_input_target_counts(input_path: Path, targets_path: Path) -> int:
    inputs = input_rows(input_path)
    targets = target_rows(targets_path)
    if inputs != targets:
        raise ValueError(f"candidate input has {inputs} rows; target TSV has {targets} rows")
    return targets


def validate_round_result(log_text: str, target_round: int, return_code: int) -> tuple[int | None, str | None, str | None]:
    match = re.search(
        r"Stopped: ([a-z_]+); completed_rounds=(\d+);.*?active_candidate_prime_classes=(\d+);",
        log_text,
    )
    if not match:
        return None, None, "classifier log lacks a recognized stop summary"
    reason, rounds_text, active_text = match.groups()
    completed = int(rounds_text)
    active = int(active_text)
    if return_code != 0:
        return completed, reason, None
    if completed == target_round:
        return completed, reason, None
    if reason == "no_active_classes" and active == 0 and completed < target_round:
        return completed, reason, None
    return completed, reason, (
        f"successful classifier exit ended at round {completed}, expected {target_round}; "
        f"only justified early finish is no_active_classes with zero active classes"
    )


def run(args: argparse.Namespace) -> int:
    validate_batch_parameters(args.start_round, args.additional_rounds, args.batch_size)
    expected_rows = validate_input_target_counts(args.input, args.targets)
    args.batch_root.mkdir(parents=True, exist_ok=True)
    source_dir = Path(__file__).resolve().parent
    comparer = source_dir / "compare_spherical_catalogue.py"
    hashes = {
        "batch_runner_sha256": sha256(Path(__file__).resolve()),
        "comparison_tool_sha256": sha256(comparer),
        "binary_sha256": sha256(args.binary),
        "input_sha256": sha256(args.input),
        "sphere_factor_sidecar_sha256": sha256(args.sidecar),
        "targets_sha256": sha256(args.targets),
        "reference_json_sha256": sha256(args.reference),
    }
    base = [
        str(args.binary), "classify", str(args.input), "1000", "10", "20261130",
        "--sphere", "--involution", "--resume", "--stall-rounds", "0",
        "--complete-through", "6", "--sphere-factor-invariants", str(args.sidecar),
        "--checkpoint", str(args.checkpoint), "--output", str(args.output),
    ]
    env = os.environ.copy()
    env["RAYON_NUM_THREADS"] = "8"
    for offset in range(args.batch_size, args.additional_rounds + 1, args.batch_size):
        start_round = args.start_round + offset - args.batch_size
        target_round = args.start_round + offset
        out_dir = args.batch_root / f"round_{target_round:04d}"
        out_dir.mkdir(parents=True, exist_ok=False)
        command = [*base, "--max-rounds", str(target_round)]
        started = datetime.now(timezone.utc).isoformat()
        log_path = out_dir / f"rounds_{start_round + 1}_{target_round}.log"
        with log_path.open("w", encoding="utf-8") as log_file:
            proc = subprocess.run(command, env=env, stdout=log_file, stderr=subprocess.STDOUT, text=True)
        log_text = log_path.read_text(encoding="utf-8")
        completed_rounds, stop_reason, round_validation_error = validate_round_result(
            log_text, target_round, proc.returncode
        )
        metadata = {
            "schema": "spherical-classification-batch-v1",
            **hashes,
            "start_round": start_round,
            "target_round": target_round,
            "completed_rounds": completed_rounds,
            "stop_reason": stop_reason,
            "round_validation_error": round_validation_error,
            "workers": 8,
            "crossing_cap": 10,
            "search_depth": 1000,
            "seed": 20261130,
            "involutions": 8,
            "stall_rounds": 0,
            "complete_through": 6,
            "vm": False,
            "command": command,
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "exit_code": proc.returncode,
            "checkpoint_sha256": sha256(args.checkpoint) if args.checkpoint.exists() else None,
            "log": log_path.name,
        }

        # Archive reports and the exact resumable state, including on failure.
        for name in (args.output.name, args.output.name + ".consolidation.tsv", args.output.name + ".diagnostics.tsv", args.output.name + ".affine.tsv"):
            path = args.output.parent / name
            if path.exists():
                shutil.copy2(path, out_dir / path.name)
        if args.checkpoint.exists():
            shutil.copy2(args.checkpoint, out_dir / args.checkpoint.name)

        comparison_path = out_dir / "comparison.json"
        if proc.returncode == 0 and (out_dir / (args.output.name + ".consolidation.tsv")).exists():
            compare_cmd = [
                sys.executable, str(comparer),
                str(out_dir / (args.output.name + ".consolidation.tsv")),
                str(args.targets), str(args.reference), "--output", str(comparison_path),
            ]
            compared = subprocess.run(compare_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            metadata["comparison_command"] = compare_cmd
            metadata["comparison_exit_code"] = compared.returncode
            if compared.returncode != 0:
                metadata["comparison_error"] = compared.stdout
            else:
                comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
                metadata["completion_check"] = comparison["completion_check"]
                metadata["component_counts"] = {
                    "reference_components": comparison["reference_components"],
                    "consolidated_components": comparison["consolidated_components"],
                    "nonempty_noncomposite_components": comparison["nonempty_noncomposite_components"],
                    "unmatched_nonempty_noncomposite_components": len(comparison["nonempty_noncomposite_components_without_reference"]),
                    "composite_components": len(comparison["composite_components"]),
                    "trivial_components": len(comparison["trivial_components"]),
                    "representative_differences": len(comparison["final_representative_differences_from_reference_orbit"]),
                }
        classified_copy = out_dir / args.output.name
        if classified_copy.exists():
            metadata["row_labels"] = labels(classified_copy)
            metadata["classified_rows"] = sum(metadata["row_labels"].values())
            metadata["target_rows"] = expected_rows
            if metadata["classified_rows"] != metadata["target_rows"]:
                metadata["row_validation_error"] = (
                    f"classification contains {metadata['classified_rows']} rows; "
                    f"input contains {metadata['target_rows']} rows"
                )
        else:
            metadata["classified_rows"] = None
            metadata["target_rows"] = expected_rows
            metadata["row_validation_error"] = f"classification output is missing: {classified_copy}"
        metadata_path = out_dir / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({
            "target_round": target_round,
            "completed_rounds": completed_rounds,
            "exit_code": proc.returncode,
            "row_labels": metadata.get("row_labels"),
            "component_counts": metadata.get("component_counts"),
            "completion_check": metadata.get("completion_check"),
            "round_validation_error": metadata.get("round_validation_error"),
            "row_validation_error": metadata.get("row_validation_error"),
            "snapshot": str(out_dir),
        }), flush=True)
        if (proc.returncode != 0 or metadata.get("comparison_exit_code", 0) != 0
                or metadata.get("round_validation_error")
                or metadata.get("row_validation_error")
                or metadata.get("classified_rows") != metadata.get("target_rows")):
            print(f"Stopped after failed batch; checkpoint preserved at {args.checkpoint}", file=sys.stderr, flush=True)
            return proc.returncode or 1
        if metadata.get("completion_check", {}).get("complete_under_named_catalogue_check"):
            print("Stopped: named-catalogue completion check passed.", flush=True)
            return 0
        if stop_reason == "no_active_classes":
            print("Stopped: classifier has no remaining active classes; catalogue comparison remains in the archived batch.", flush=True)
            return 0
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--sidecar", type=Path, required=True)
    p.add_argument("--targets", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--batch-root", type=Path, required=True)
    p.add_argument("--start-round", type=int, required=True)
    p.add_argument("--additional-rounds", type=int, default=900)
    p.add_argument("--batch-size", type=int, default=100)
    args = p.parse_args()
    try:
        return run(args)
    except ValueError as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
