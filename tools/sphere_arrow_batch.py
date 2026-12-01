#!/usr/bin/env python3
"""Batch exact spherical arrow-polynomial evaluation for prepared targets."""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import importlib.machinery
import json
from pathlib import Path
import sys
import time

from arrow_polynomial import mirror_key, orbit_key, parse_polynomial, polynomial_key_text

KN = None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_extension(directory: str) -> None:
    global KN
    sys.path.insert(0, directory)
    import knotoID_cpp as kn
    KN = kn


def eval_code(code: str) -> str:
    diagram = KN.PlanarDiagram(False, False)
    diagram.load_from_string_extended_gauss_code(code, False)
    engine = KN.PolynomialInvariant(diagram, False, True, False)
    engine.set_timeout(30)
    return engine.get_polynomial_recursive("frontier", True).to_string().strip()


def mirror_code(visits: str, signs: str) -> str:
    vals = [int(x) for x in visits.split()]
    mirrored_visits = " ".join(str(-x) for x in vals)
    mirrored_signs = "".join("-" if x == "+" else "+" for x in signs)
    return f"{mirrored_visits}\t{mirrored_signs}"


def process_chunk(chunk):
    out = []
    for target_id, visits, signs in chunk:
        if not visits:
            out.append((target_id, "+ 1", "+ 1", "1=1/1", ""))
            continue
        try:
            direct = eval_code(f"{visits}\t{signs}")
            mirrored = eval_code(mirror_code(visits, signs))
            direct_key = parse_polynomial(direct)
            mirror_eval_key = parse_polynomial(mirrored)
            expected_mirror = mirror_key(direct_key)
            if mirror_eval_key != expected_mirror:
                raise ValueError("mirror evaluation is not A exponent inversion with L_i fixed")
            orbit = min(direct_key, mirror_eval_key)
            out.append((target_id, direct, mirrored, polynomial_key_text(orbit), ""))
        except Exception as exc:
            out.append((target_id, "", "", "", f"{type(exc).__name__}: {exc}".replace("\t", " ").replace("\n", " ")))
    return out


def read_targets(path: Path):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        required = {"id", "visits", "signs", "aux_tail_arcs"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise SystemExit(f"target file must contain columns {sorted(required)}")
        return [(row["id"], row["visits"], row["signs"]) for row in reader]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--extension-dir", type=Path, default=Path("/opt/anaconda3/envs/knoodle/lib/python3.10/site-packages"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--chunk-size", type=int, default=16)
    args = parser.parse_args()
    args.targets = args.targets.resolve()
    args.output_dir = args.output_dir.resolve()
    args.extension_dir = args.extension_dir.resolve()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "arrow_polynomials.tsv"
    metadata_file = args.output_dir / "arrow_metadata.json"
    if output.exists() or metadata_file.exists():
        raise SystemExit("output already exists; use a fresh directory")
    spec = importlib.machinery.PathFinder.find_spec("knotoID_cpp", [str(args.extension_dir)])
    if spec is None or not spec.origin:
        raise SystemExit(f"knotoID_cpp not found in {args.extension_dir}")
    extension = Path(spec.origin).resolve()
    rows = read_targets(args.targets)
    if len({row[0] for row in rows}) != len(rows):
        raise SystemExit("target IDs are not unique")

    # Explicitly pin the target-zero value using both empty and RI-circle input.
    load_extension(str(args.extension_dir))
    empty_value = eval_code("empty_diagram")
    circle_value = eval_code("-1 1\t-")
    if parse_polynomial(empty_value) != parse_polynomial("+ 1") or parse_polynomial(circle_value) != parse_polynomial("+ 1"):
        raise SystemExit(f"trivial value check failed: empty={empty_value!r}, RI circle={circle_value!r}")

    started = time.time()
    chunks = [rows[i:i + args.chunk_size] for i in range(0, len(rows), args.chunk_size)]
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers, initializer=load_extension,
                                                 initargs=(str(args.extension_dir),)) as pool:
        nested = list(pool.map(process_chunk, chunks))
    results = [row for chunk in nested for row in chunk]
    results.sort(key=lambda row: int(row[0][1:]))
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["id", "arrow_polynomial", "mirror_arrow_polynomial", "polynomial_orbit_key", "error"])
        writer.writerows(results)
    errors = sum(bool(row[4]) for row in results)
    metadata = {
        "input": str(args.targets), "input_sha256": sha256(args.targets), "input_rows": len(rows),
        "output": output.name, "output_sha256": sha256(output), "output_rows": len(results), "errors": errors,
        "extension": str(extension), "extension_sha256": sha256(extension),
        "space": "sphere", "invariant": "arrow polynomial",
        "evaluation": "PlanarDiagram(False,False); PolynomialInvariant(False,True); get_polynomial_recursive('frontier',True)",
        "diagram_simplification": False, "workers": args.workers, "chunk_size": args.chunk_size,
        "mirror_normalization": "parse exact Laurent terms; negate only A exponents; preserve L_i arrow variables; directly evaluate mirror and require exact equality",
        "empty_diagram_polynomial": empty_value, "one_crossing_RI_circle_polynomial": circle_value,
        "trivial_value_check": "passed; both equal +1",
        "elapsed_seconds": round(time.time() - started, 3),
    }
    metadata_file.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2, sort_keys=True))
    if errors:
        raise SystemExit(f"{errors} arrow rows failed; inspect the error column")


if __name__ == "__main__":
    main()
