#!/usr/bin/env python3
"""Bounded native Knoto-ID evaluation for raw Rust generator TSVs."""
from __future__ import annotations

import argparse
import csv
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arrow_polynomial import orbit_key, polynomial_key_text, parse_polynomial
POLY_PATH = Path(__file__).resolve().parents[1] / "proofs/planar_up_to_five/primeness/vendor/tools/lower_crossing/polynomials.py"
import importlib.util
_spec = importlib.util.spec_from_file_location("_eval_planar_polynomials", POLY_PATH)
_planar = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _planar
_spec.loader.exec_module(_planar)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_rows(reader, space, batch_size, rowno):
    batch = []
    expected = 3 if space == "planar" else 2
    while len(batch) < batch_size:
        try:
            fields = next(reader)
        except StopIteration:
            break
        rowno += 1
        if len(fields) != expected:
            raise ValueError(f"raw {space} row {rowno}: expected {expected} TSV fields, got {len(fields)}")
        if space == "planar":
            gc, signs, arcs = (x.strip() for x in fields)
        else:
            gc, signs = (x.strip() for x in fields)
            arcs = ""
        if not gc or gc == "empty_diagram":
            raise ValueError(f"raw input row {rowno} must contain a generated nonempty diagram")
        visits = gc.split()
        if not all(re.fullmatch(r"-?\d+", x) for x in visits) or len(visits) != 2 * len(signs):
            raise ValueError(f"invalid Gauss visits/signs in raw row {rowno}")
        if any(x not in "+-" for x in signs):
            raise ValueError(f"invalid crossing signs in raw row {rowno}")
        if space == "planar" and any(not re.fullmatch(r"\d+", x) for x in arcs.split()):
            raise ValueError(f"invalid exterior arcs in raw row {rowno}")
        batch.append((rowno, gc, signs, arcs))
    return batch, rowno


def invoke(engine, batch, space, invariant, timeout, dbc_engine=None):
    with tempfile.TemporaryDirectory(prefix="knotoid-eval-") as td:
        source, output = Path(td) / "in.gauss", Path(td) / "out.txt"
        source.write_text("".join(("empty_diagram\n" if gc == "empty_diagram" else
                                    f"{gc}\t{signs}" + (f"\t{arcs}" if space == "planar" else "") + "\n")
                                   for _, gc, signs, arcs in batch), encoding="utf-8")
        if invariant == "dbc":
            if dbc_engine is None:
                raise ValueError("--dbc-engine is required for planar DBC evaluation")
            cmd = [str(dbc_engine), "--input", str(source), "--timeout", str(timeout)]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout * len(batch) + 20)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"DBC adapter batch exceeded timeout: {exc}") from exc
            if proc.returncode:
                raise RuntimeError(f"DBC adapter exit {proc.returncode}: {proc.stderr[-1200:]}")
            lines = [s.strip() for s in proc.stdout.splitlines() if s.strip()]
            if len(lines) != len(batch):
                raise RuntimeError(f"DBC adapter returned {len(lines)} lines for {len(batch)} diagrams")
            values = []
            for line in lines:
                m = re.fullmatch(r"Polynomial:\s*(.+)", line)
                if not m or m.group(1) == "TIMEOUT":
                    raise RuntimeError(f"invalid or timed-out DBC result: {line!r}")
                _planar.parse_polynomial(m.group(1))
                values.append(m.group(1))
            return values
        cmd = [str(engine), "--input-format=gauss", "--closure-method=open", "--polynomial-method=frontier",
               "--no-diagram-simplification", "--timeout", str(timeout), "--output", str(output)]
        if space == "planar":
            cmd.append("--planar")
        if invariant in ("arrow", "loop"):
            cmd.append("--arrow-polynomial")
        elif invariant == "dbc":
            cmd.extend(("--planar", "--double-branched-cover"))
        try:
            proc = subprocess.run(cmd + [str(source)], capture_output=True, text=True,
                                  timeout=timeout * len(batch) + 20)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Knoto-ID batch exceeded timeout: {exc}") from exc
        if proc.returncode:
            raise RuntimeError(f"Knoto-ID exit {proc.returncode}: {proc.stderr[-1200:]}")
        if not output.exists():
            raise RuntimeError("Knoto-ID did not create its result file")
        lines = [s.strip() for s in output.read_text(encoding="utf-8").splitlines() if s.strip()]
        if len(lines) != len(batch):
            raise RuntimeError(f"Knoto-ID returned {len(lines)} lines for {len(batch)} diagrams")
        values = []
        for line in lines:
            m = re.fullmatch(r"Polynomial:\s*(.+)", line)
            if not m or m.group(1) == "TIMEOUT":
                raise RuntimeError(f"invalid or timed-out Knoto-ID result: {line!r}")
            if invariant == "arrow":
                parse_polynomial(m.group(1))
            elif invariant in ("loop", "dbc"):
                _planar.parse_polynomial(m.group(1))
            values.append(m.group(1))
        return values


def evaluate_batch(writer, batch, engine, space, timeout, dbc_engine=None):
    if space == "planar":
        loop = invoke(engine, batch, space, "loop", timeout)
        dbc = invoke(engine, batch, space, "dbc", timeout, dbc_engine)
        for (_, gc, signs, arcs), p, d in zip(batch, loop, dbc, strict=True):
            writer.writerow([gc, signs, arcs, p, d, ""])
    else:
        polys = invoke(engine, batch, space, "arrow", timeout)
        for (row, gc, signs, _), p in zip(batch, polys, strict=True):
            writer.writerow([row, gc, signs, p, polynomial_key_text(orbit_key(p)), ""])
    return len(batch)


def evaluate_batch_to_rows(batch, engine, space, timeout, dbc_engine=None):
    class Capture:
        def __init__(self):
            self.rows = []
        def writerow(self, row):
            self.rows.append(row)
    sink = Capture()
    evaluate_batch(sink, batch, engine, space, timeout, dbc_engine)
    return sink.rows


def preflight(engine, space, timeout, dbc_engine):
    empty_rows = {}
    for inv in (("arrow",) if space == "spherical" else ("loop", "dbc")):
        empty_rows[inv] = invoke(engine, [(0, "empty_diagram", "", "")], space, inv, timeout, dbc_engine)[0]
    if space == "spherical":
        if orbit_key(empty_rows["arrow"]) != orbit_key("+ 1"):
            raise RuntimeError(f"crossing-free arrow normalization mismatch: {empty_rows['arrow']!r}")
    elif (_planar.parse_polynomial(empty_rows["loop"]) != _planar.parse_polynomial("+ 1") or
          _planar.parse_polynomial(empty_rows["dbc"]) != _planar.parse_polynomial("+ v")):
        raise RuntimeError(f"crossing-free planar normalization mismatch: {empty_rows!r}")
    return empty_rows


def version_text(path, *args):
    try:
        p = subprocess.run([str(path), *args], capture_output=True, text=True, timeout=10)
        if p.returncode == 0:
            return (p.stdout or p.stderr).strip().splitlines()[0][:1000]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "unsupported"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True, help="headerless raw generator TSV")
    ap.add_argument("--space", choices=("planar", "spherical"), required=True)
    ap.add_argument("--engine", type=Path, required=True)
    ap.add_argument("--dbc-engine", type=Path, help="raw Knoto-ID DBC adapter; required for planar runs")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--timeout", type=int, default=120, help="per-diagram native timeout in seconds")
    a = ap.parse_args(argv)
    a.input, a.engine, a.output = a.input.resolve(), a.engine.resolve(), a.output.resolve()
    if a.dbc_engine:
        a.dbc_engine = a.dbc_engine.resolve()
    metadata_path = a.output.with_suffix(a.output.suffix + ".metadata.json")
    if a.output.exists() or metadata_path.exists():
        raise SystemExit("output or metadata already exists")
    if not a.input.is_file() or not a.engine.is_file() or not a.engine.stat().st_mode & 0o111:
        raise SystemExit("input and executable engine must exist")
    if a.space == "planar" and (not a.dbc_engine or not a.dbc_engine.is_file() or not a.dbc_engine.stat().st_mode & 0o111):
        raise SystemExit("planar runs require an executable --dbc-engine adapter")
    if a.workers < 1 or a.batch_size < 1 or a.timeout < 1:
        raise SystemExit("workers, batch-size, and timeout must be positive")
    # Verify invariant normalization before creating the potentially long run's output.
    empty_rows = preflight(a.engine, a.space, a.timeout, a.dbc_engine)
    engine_version = version_text(a.engine, "--version")
    dbc_version = version_text(a.dbc_engine, "--version") if a.dbc_engine else None
    a.output.parent.mkdir(parents=True, exist_ok=True)
    started, count, rowno = time.time(), 0, 0
    # A staging file avoids leaving an apparently complete result after failures.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=a.output.parent,
                                     prefix=f".{a.output.name}.", delete=False) as tmp:
        stage = Path(tmp.name)
        try:
            writer = csv.writer(tmp, delimiter="\t", lineterminator="\n")
            if a.space == "planar":
                writer.writerow(["gauss_code", "crossing_signs", "exterior_arcs", "loop_arrow_polynomial", "dbc_jones", "error"])
            else:
                writer.writerow(["source_row", "gauss_code", "crossing_signs", "arrow_polynomial", "arrow_orbit_key", "error"])
            with a.input.open(encoding="utf-8", newline="") as src:
                reader = csv.reader(src, delimiter="\t")
                with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
                    pending = []
                    exhausted = False
                    while pending or not exhausted:
                        while not exhausted and len(pending) < a.workers:
                            batch, rowno = read_rows(reader, a.space, a.batch_size, rowno)
                            if not batch:
                                exhausted = True
                                break
                            pending.append((batch, pool.submit(evaluate_batch_to_rows, batch, a.engine, a.space, a.timeout, a.dbc_engine)))
                        if pending:
                            batch, future = pending.pop(0)
                            for output_row in future.result():
                                writer.writerow(output_row)
                            count += len(batch)
                            print(f"evaluated {count} raw diagrams", file=sys.stderr, flush=True)
            tmp.flush()
        except BaseException:
            stage.unlink(missing_ok=True)
            raise
    try:
        os.link(stage, a.output)
    except FileExistsError:
        stage.unlink(missing_ok=True)
        raise SystemExit("output appeared during evaluation; refusing to overwrite")
    stage.unlink(missing_ok=True)
    metadata = {"input": str(a.input), "input_sha256": sha256(a.input),
                "engine": str(a.engine), "engine_sha256": sha256(a.engine),
                "engine_version": engine_version,
                "output": a.output.name, "output_sha256": sha256(a.output),
                "rows": count,
                "space": a.space, "batch_size": a.batch_size, "workers": a.workers,
                "timeout_seconds_per_diagram": a.timeout, "method": "frontier",
                "crossing_free": ({"arrow_polynomial": empty_rows["arrow"],
                                   "arrow_orbit_key": polynomial_key_text(orbit_key(empty_rows["arrow"]))}
                                  if a.space == "spherical" else
                                  {"loop_arrow_polynomial": empty_rows["loop"], "dbc_jones": empty_rows["dbc"]}),
                "empty_diagram_check": "passed",
                "elapsed_seconds": round(time.time() - started, 3)}
    if a.dbc_engine:
        metadata["dbc_engine"] = str(a.dbc_engine)
        metadata["dbc_engine_sha256"] = sha256(a.dbc_engine)
        metadata["dbc_engine_version"] = dbc_version
    meta_tmp = metadata_path.with_name(f".{metadata_path.name}.tmp")
    try:
        with meta_tmp.open("x", encoding="utf-8") as mf:
            mf.write(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
        os.link(meta_tmp, metadata_path)
    except BaseException:
        a.output.unlink(missing_ok=True)
        raise
    finally:
        meta_tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
