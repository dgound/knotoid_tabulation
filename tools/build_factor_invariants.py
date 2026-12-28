#!/usr/bin/env python3
"""Build a deterministic canonical factor-invariant sidecar from frontier TSV."""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
POLY_PATH = ROOT / "proofs/planar_up_to_five/primeness/vendor/tools/lower_crossing/polynomials.py"
spec = importlib.util.spec_from_file_location("lower_crossing_polynomials", POLY_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"cannot import parser at {POLY_PATH}")
polynomials = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = polynomials
spec.loader.exec_module(polynomials)
parse_polynomial = polynomials.parse_polynomial
polynomial_key_text = polynomials.polynomial_key_text
GaussDiagram = polynomials.GaussDiagram

HEADER = "gauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key\n"
MAX_SIDECAR_BYTES = 256 * 1024 * 1024


def normalize(code: str, signs: str, exterior: str) -> tuple[str, str, str, int]:
    diagram = GaussDiagram.from_fields(code, signs, exterior)
    relabel: dict[int, int] = {}
    normalized_visits: list[str] = []
    normalized_signs: list[str] = []
    for visit in diagram.crossings:
        old = abs(visit)
        if old not in relabel:
            relabel[old] = len(relabel) + 1
            normalized_signs.append("+" if diagram.signs[old - 1] > 0 else "-")
        label = relabel[old]
        normalized_visits.append(str(label if visit > 0 else -label))
    normalized_exterior = tuple(sorted(diagram.exterior_arcs))
    return (" ".join(normalized_visits), "".join(normalized_signs),
            " ".join(map(str, normalized_exterior)), len(diagram.crossings) // 2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-crossings", type=int, default=4)
    args = parser.parse_args()
    if args.max_crossings < 0:
        raise SystemExit("--max-crossings must be nonnegative")
    source = args.input.resolve()
    output = args.output.resolve()
    if not source.is_file():
        raise SystemExit(f"input not found: {source}")
    if source == output or output.exists():
        raise SystemExit(f"refusing to overwrite output: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    rows = selected_rows = errors = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    body_fd, body_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".body", dir=output.parent)
    try:
        with source.open("rb") as stream, os.fdopen(body_fd, "wb") as body:
            header = stream.readline()
            digest.update(header)
            try:
                names = header.decode("utf-8").rstrip("\r\n").split("\t")
            except UnicodeDecodeError as exc:
                raise SystemExit("input header is not UTF-8") from exc
            required = {"gauss_code", "crossing_signs", "exterior_arcs", "loop_arrow_polynomial", "dbc_jones", "error"}
            if not required.issubset(names):
                raise SystemExit(f"input missing columns: {sorted(required - set(names))}")
            ix = {name: names.index(name) for name in required}
            for line_no, raw in enumerate(stream, 2):
                digest.update(raw)
                rows += 1
                try:
                    cells = raw.decode("utf-8").rstrip("\r\n").split("\t")
                    if len(cells) != len(names):
                        raise ValueError(f"expected {len(names)} columns, got {len(cells)}")
                    if cells[ix["error"]].strip():
                        errors += 1
                        raise ValueError(f"input row has error field {cells[ix['error']]!r}")
                    code, signs, exterior, crossing_count = normalize(
                        cells[ix["gauss_code"]], cells[ix["crossing_signs"]], cells[ix["exterior_arcs"]])
                    if crossing_count > args.max_crossings:
                        continue
                    loop_key = polynomial_key_text(parse_polynomial(cells[ix["loop_arrow_polynomial"]]))
                    dbc_key = polynomial_key_text(parse_polynomial(cells[ix["dbc_jones"]]))
                    body.write(("\t".join((code, signs, exterior, loop_key, dbc_key)) + "\n").encode("utf-8"))
                    selected_rows += 1
                except Exception as exc:
                    raise SystemExit(f"malformed input at line {line_no}: {exc}") from exc
            body.flush()
            os.fsync(body.fileno())
    except BaseException:
        try:
            os.unlink(body_name)
        except FileNotFoundError:
            pass
        raise
    source_hash = digest.hexdigest()
    prefix = (f"#schema=knotoid-factor-invariants-v1\n#source_sha256={source_hash}\n"
              f"#max_crossings={args.max_crossings}\n").encode("ascii")
    body_size = os.path.getsize(body_name)
    size = len(prefix) + len(HEADER.encode()) + body_size
    if size > MAX_SIDECAR_BYTES:
        raise SystemExit(f"sidecar budget exceeded: {size} bytes > {MAX_SIDECAR_BYTES}")
    fd, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(prefix)
            out.write(HEADER.encode("ascii"))
            with open(body_name, "rb") as body:
                while chunk := body.read(1024 * 1024):
                    out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        os.link(temp_name, output)
        os.unlink(temp_name)
        os.unlink(body_name)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        try:
            os.unlink(body_name)
        except FileNotFoundError:
            pass
        raise
    print(f"source_sha256={source_hash} input_rows={rows} factor_rows={selected_rows} errors={errors} bytes={size} output={output}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
