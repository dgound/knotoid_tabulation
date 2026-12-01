#!/usr/bin/env python3
"""Read-only Arrow-key audit of target/history codes in a classifier checkpoint."""

from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]
MAGIC = b"KNOTOID_CHECKPOINT_V2"
HISTORY_MARKER = "consolidated_target_history_v1="
POLY_RE = re.compile(r"^Polynomial:\s*(.*?)\s*$", re.MULTILINE)
FLAGS = [
    "--input-format=gauss",
    "--arrow-polynomial",
    "--no-diagram-simplification",
    "--polynomial-method=frontier",
    "--nb-moves-III=0",
    "--nb-unsuccessfull-moves-III=0",
]


@dataclass
class Record:
    gc: str
    partition: str
    status: str
    diagnostic: str
    target: str
    affine: str


@dataclass
class Snapshot:
    input: str
    settings: str
    round: int
    stable: int
    records: list[Record]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_string(data: bytes, at: int) -> tuple[str, int]:
    if at + 8 > len(data):
        raise ValueError("truncated checkpoint string length")
    size = int.from_bytes(data[at : at + 8], "little")
    at += 8
    end = at + size
    if end > len(data):
        raise ValueError("truncated checkpoint string")
    return data[at:end].decode("utf-8"), end


def read_num(data: bytes, at: int) -> tuple[int, int]:
    if at + 8 > len(data):
        raise ValueError("truncated checkpoint integer")
    return int.from_bytes(data[at : at + 8], "little"), at + 8


def decode_checkpoint(data: bytes) -> Snapshot:
    if not data.startswith(MAGIC):
        raise ValueError("checkpoint magic mismatch")
    at = len(MAGIC)
    input_text, at = read_string(data, at)
    settings, at = read_string(data, at)
    round_no, at = read_num(data, at)
    stable, at = read_num(data, at)
    count, at = read_num(data, at)
    records = []
    for _ in range(count):
        values = []
        for _field in range(6):
            value, at = read_string(data, at)
            values.append(value)
        records.append(Record(*values))
    if at != len(data):
        raise ValueError("trailing checkpoint bytes")
    return Snapshot(input_text, settings, round_no, stable, records)


def parse_code(text: str) -> tuple[str, str]:
    if text == "empty_diagram":
        return "", ""
    fields = text.split("\t")
    if len(fields) != 3:
        raise ValueError(f"malformed saved Gauss code: {text!r}")
    visits = [int(x) for x in fields[0].split()] if fields[0].strip() else []
    signs = [1 if x == "+" else -1 if x == "-" else 0 for x in fields[1]]
    if any(not x for x in signs) or len(visits) != 2 * len(signs):
        raise ValueError(f"saved Gauss code has inconsistent crossings/signs: {text!r}")
    by_label: dict[int, set[int]] = {}
    sign_by_label: dict[int, int] = {}
    for visit in visits:
        if not visit:
            raise ValueError("zero crossing visit")
        by_label.setdefault(abs(visit), set()).add(1 if visit > 0 else -1)
    if by_label and (set(by_label) != set(range(1, len(signs) + 1)) or any(v != {-1, 1} for v in by_label.values())):
        raise ValueError(f"saved Gauss code crossing labels are invalid: {text!r}")
    for i, sign in enumerate(signs, 1):
        sign_by_label[i] = sign
    renumber: dict[int, int] = {}
    canonical_signs = []
    canonical_visits = []
    for visit in visits:
        old = abs(visit)
        if old not in renumber:
            renumber[old] = len(renumber) + 1
            canonical_signs.append(sign_by_label[old])
        new = renumber[old]
        canonical_visits.append(new if visit > 0 else -new)
    return " ".join(map(str, canonical_visits)), "".join("+" if s > 0 else "-" for s in canonical_signs)


def target_history(diagnostic: str) -> list[str]:
    if diagnostic.count("consolidated_target_history_") > 1:
        raise ValueError("duplicate/unsupported saved history marker")
    if HISTORY_MARKER not in diagnostic:
        if "consolidated_target_history_" in diagnostic:
            raise ValueError("unsupported saved history version")
        return []
    payload = diagnostic.split(HISTORY_MARKER, 1)[1]
    if ";" in payload or not payload:
        raise ValueError("malformed saved history payload")
    out = []
    prior = None
    for item in payload.split(","):
        text = bytes.fromhex(item).decode("utf-8")
        if prior is not None and text <= prior:
            raise ValueError("saved history entries are not strictly ordered")
        prior = text
        parse_code(text)
        out.append(text)
    return out


def run_batch(args):
    engine, out_dir, worker, rows = args
    input_path = out_dir / f"target_batch_{worker:02d}.gauss"
    log_path = out_dir / f"target_batch_{worker:02d}.log"
    input_path.write_text("\n".join(rows) + "\n")
    result = subprocess.run(
        [str(engine), *FLAGS, str(input_path)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=3600,
    )
    log_path.write_text(result.stdout)
    if result.returncode or re.search(r"\b(?:TIMEOUT|ERROR)\b", result.stdout):
        raise RuntimeError(f"Arrow evaluation batch {worker} failed; see {log_path}")
    polynomials = POLY_RE.findall(result.stdout)
    if len(polynomials) != len(rows):
        raise RuntimeError(f"batch {worker}: expected {len(rows)} Arrow values, got {len(polynomials)}")
    return worker, polynomials


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("source_input", type=Path, help="exact TSV passed to the classifier")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--engine", type=Path, required=True, help="Knoto-ID 1.4.0 executable")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    raw_checkpoint = args.checkpoint.read_bytes()
    snapshot = decode_checkpoint(raw_checkpoint)
    if snapshot.round < 5:
        raise SystemExit(f"refusing checkpoint round {snapshot.round}; wait for round >= 5")
    if "topology=sphere-v1" not in snapshot.settings:
        raise SystemExit("checkpoint is not pinned to topology=sphere-v1")
    source_text = args.source_input.read_text()
    if source_text != snapshot.input:
        raise SystemExit("source input bytes differ from checkpoint input")
    source_rows = [line.split("\t") for line in source_text.splitlines() if line.strip()]
    if len(source_rows) != len(snapshot.records):
        raise SystemExit("source row count differs from checkpoint")
    for i, (fields, record) in enumerate(zip(source_rows, snapshot.records), 1):
        if len(fields) != 4 or record.partition != fields[2]:
            raise SystemExit(f"checkpoint row {i} partition does not match supplied source partition")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    copied_checkpoint = args.out_dir / f"state_round_{snapshot.round}.checkpoint"
    copied_checkpoint.write_bytes(raw_checkpoint)
    if sha256_bytes(copied_checkpoint.read_bytes()) != sha256_bytes(raw_checkpoint):
        raise RuntimeError("checkpoint copy hash mismatch")

    relations: list[tuple[int, str, str, str, str]] = []
    codes: dict[tuple[str, str], int] = {}
    for row_no, record in enumerate(snapshot.records, 1):
        saved = set(target_history(record.diagnostic))
        if record.target:
            saved.add(record.target)
        for target in sorted(saved):
            visits, signs = parse_code(target)
            key = (visits, signs)
            code_id = codes.setdefault(key, len(codes))
            relations.append((row_no, record.partition, target, visits, signs))
    by_id = [None] * len(codes)
    for code, code_id in codes.items():
        by_id[code_id] = code

    n_workers = max(1, args.workers)
    chunk_size = (len(by_id) + n_workers - 1) // n_workers if by_id else 1
    jobs = []
    for worker in range(n_workers):
        chunk = by_id[worker * chunk_size : (worker + 1) * chunk_size]
        if chunk:
            lines = ["empty_diagram" if not v and not s else f"{v} {s}" for v, s in chunk]
            jobs.append((args.engine, args.out_dir, worker, lines))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
        futures = [pool.submit(run_batch, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            worker, polys = future.result()
            results[worker] = polys

    sys.path.insert(0, str(SOURCE / "tools"))
    import arrow_polynomial

    raw_by_id = [None] * len(by_id)
    key_by_id = [None] * len(by_id)
    for worker, polys in results.items():
        start = worker * chunk_size
        raw_by_id[start : start + len(polys)] = polys
        key_by_id[start : start + len(polys)] = [arrow_polynomial.polynomial_key_text(arrow_polynomial.orbit_key(p)) for p in polys]
    id_by_code = {code: i for i, code in enumerate(by_id)}
    comparisons = []
    for row_no, source_partition, target_text, visits, signs in relations:
        code_id = id_by_code[(visits, signs)]
        computed = key_by_id[code_id]
        comparisons.append((row_no, source_partition, visits, signs, computed, computed == source_partition))

    copied_rows = []
    import csv
    import io
    out_buffer = io.StringIO()
    writer = csv.writer(out_buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(["id", "visits", "signs", "arrow_polynomial", "arrow_orbit_key"])
    for i, ((visits, signs), polynomial, key) in enumerate(zip(by_id, raw_by_id, key_by_id)):
        writer.writerow([i, visits, signs, polynomial, key])
    (args.out_dir / "polynomials.tsv").write_text(out_buffer.getvalue())

    out_buffer = io.StringIO()
    writer = csv.writer(out_buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(["source_row", "source_partition", "target_visits", "target_signs", "computed_arrow_orbit_key", "matches"])
    for row_no, partition, visits, signs, computed, matches in comparisons:
        writer.writerow([row_no, partition, visits, signs, computed, str(matches).lower()])
    (args.out_dir / "comparisons.tsv").write_text(out_buffer.getvalue())

    mismatches = [r for r in comparisons if not r[-1]]
    engine_version_text = subprocess.run([str(args.engine), "--version"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True).stdout
    version_match = re.search(r"Knoto-ID version:\s*(.+)", engine_version_text)
    if not version_match:
        raise RuntimeError("could not determine Knoto-ID version")
    def hash_file(path: Path) -> str:
        return sha256_bytes(path.read_bytes())
    summary = {
        "schema": "sphere-saved-target-arrow-audit-v1",
        "round": snapshot.round,
        "checkpoint_sha256": sha256_bytes(raw_checkpoint),
        "copied_checkpoint": copied_checkpoint.name,
        "source_input_sha256": hash_file(args.source_input),
        "engine": {"path": str(args.engine.resolve()), "version": version_match.group(1).strip(), "sha256": hash_file(args.engine)},
        "flags": FLAGS,
        "workers": args.workers,
        "source_rows": len(snapshot.records),
        "distinct_saved_target_codes": len(by_id),
        "source_target_comparisons": len(comparisons),
        "mismatches": len(mismatches),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
