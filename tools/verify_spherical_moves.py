#!/usr/bin/env python3
"""Exact oriented Arrow-polynomial audit for emitted spherical move edges."""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import csv
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


POLY_RE = re.compile(r"^Polynomial:\s*(.*?)\s*$", re.MULTILINE)
FACTOR_RE = re.compile(r"^(A|L[0-9]+)(?:\^\((-?\d+)\)|\^(-?\d+))?$")
AUDIT_HEADER = "source_visits\tsource_signs\tmove\ttarget_visits\ttarget_signs"
FOOTER_RE = re.compile(
    r"^test result: ok\. \d+ passed; \d+ failed; \d+ ignored; \d+ measured; "
    r"\d+ filtered out; finished in [0-9.]+s$"
)
MOVE_RE = re.compile(
    r"^(?:RemoveR1\(-?\d+\)|RemoveR2\(\[[0-9,\s-]+\]\)|"
    r"R3 \{ .+ \}|AddR1 \{ .+ \}|AddR2 \{ .+ \})$"
)
CLI_FLAGS = [
    "--input-format=gauss",
    "--arrow-polynomial",
    "--no-diagram-simplification",
    "--polynomial-method=frontier",
    "--nb-moves-III=0",
    "--nb-unsuccessfull-moves-III=0",
]


def scan_terms(source: str) -> list[tuple[int, str]]:
    """Split a printed Laurent polynomial at top-level +/- signs."""
    s = source.strip()
    out: list[tuple[int, str]] = []
    depth = 0
    start = 0
    sign = 1
    if s.startswith(("+", "-")):
        sign = -1 if s[0] == "-" else 1
        start = 1
    for i, char in enumerate(s[start:], start=start):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and char in "+-":
            term = s[start:i].strip()
            if term:
                out.append((sign, term))
            sign = -1 if char == "-" else 1
            start = i + 1
    term = s[start:].strip()
    if term:
        out.append((sign, term))
    return out


def parse_polynomial(source: str) -> tuple[tuple[tuple[str, int], int], ...]:
    """Parse printed integer-coefficient A/L Laurent polynomials exactly."""
    if not source.strip() or "TIMEOUT" in source or "ERROR" in source:
        raise ValueError(f"missing or failed Arrow polynomial: {source!r}")
    terms: dict[tuple[tuple[str, int], ...], int] = {}
    for sign, raw_term in scan_terms(source):
        coeff = sign
        monomial: dict[str, int] = {}
        for factor in raw_term.replace(" ", "").split("*"):
            if not factor:
                continue
            if factor.isdigit():
                coeff *= int(factor)
                continue
            match = FACTOR_RE.fullmatch(factor)
            if not match:
                raise ValueError(f"unrecognized Arrow polynomial factor {factor!r} in {source!r}")
            variable, parenthesized_exp, plain_exp = match.groups()
            exponent = int(parenthesized_exp or plain_exp or "1")
            monomial[variable] = monomial.get(variable, 0) + exponent
        key = tuple(sorted((v, e) for v, e in monomial.items() if e))
        terms[key] = terms.get(key, 0) + coeff
    if not terms:
        raise ValueError(f"empty Arrow polynomial: {source!r}")
    return tuple(sorted((key, coeff) for key, coeff in terms.items() if coeff))


def validate_diagram(visits: str, signs: str, line_no: int) -> tuple[str, str]:
    visits = " ".join(visits.split())
    signs = signs.strip()
    try:
        crossing_visits = [int(x) for x in visits.split()] if visits else []
    except ValueError as error:
        raise ValueError(f"audit line {line_no}: crossing visits must be integers") from error
    if any(x == 0 for x in crossing_visits) or any(ch not in "+-" for ch in signs):
        raise ValueError(f"audit line {line_no}: malformed crossing/sign data")
    n = len(signs)
    if len(crossing_visits) != 2 * n:
        raise ValueError(f"audit line {line_no}: crossing count and signs disagree")
    seen: dict[int, set[int]] = {}
    for visit in crossing_visits:
        seen.setdefault(abs(visit), set()).add(1 if visit > 0 else -1)
    if seen and (set(seen) != set(range(1, n + 1)) or any(v != {-1, 1} for v in seen.values())):
        raise ValueError(f"audit line {line_no}: crossing labels are not paired and contiguous")
    return visits, signs


def read_edges(path: Path):
    lines = path.read_text().splitlines()
    try:
        header = lines.index(AUDIT_HEADER)
    except ValueError as error:
        raise RuntimeError(f"missing audit header in {path}") from error
    edges = []
    diagrams: dict[tuple[str, str], int] = {}

    def intern(visits: str, signs: str) -> int:
        key = (" ".join(visits.split()), signs.strip())
        if key not in diagrams:
            diagrams[key] = len(diagrams)
        return diagrams[key]

    footer_started = False
    saw_emit_footer = False
    for line_no, line in enumerate(lines[header + 1 :], header + 2):
        if not line:
            if footer_started:
                continue
            raise RuntimeError(f"audit line {line_no}: unexpected blank line inside TSV body")
        if line == "test emit_small_sphere_move_audit ... ok":
            if footer_started or saw_emit_footer:
                raise RuntimeError(f"audit line {line_no}: repeated or misplaced test footer")
            footer_started = True
            saw_emit_footer = True
            continue
        if FOOTER_RE.fullmatch(line):
            if not footer_started:
                raise RuntimeError(f"audit line {line_no}: test summary precedes emitter footer")
            continue
        if footer_started:
            raise RuntimeError(f"audit line {line_no}: unexpected text after TSV footer: {line!r}")
        fields = line.split("\t")
        if len(fields) != 5:
            raise RuntimeError(f"audit line {line_no}: expected exactly five TSV fields")
        src_visits, src_signs, movement, dst_visits, dst_signs = fields
        if not MOVE_RE.fullmatch(movement):
            raise RuntimeError(f"audit line {line_no}: unknown or malformed move {movement!r}")
        src_visits, src_signs = validate_diagram(src_visits, src_signs, line_no)
        dst_visits, dst_signs = validate_diagram(dst_visits, dst_signs, line_no)
        src = intern(src_visits, src_signs)
        dst = intern(dst_visits, dst_signs)
        edges.append((src, dst, movement))
    if not saw_emit_footer:
        raise RuntimeError("audit file is missing the recognized Rust test footer")
    if not edges:
        raise RuntimeError("audit file contains no move edges")
    return diagrams, edges


def gauss_line(code: tuple[str, str]) -> str:
    visits, signs = code
    return "empty_diagram" if not visits and not signs else f"{visits} {signs}"


def run_batch(args):
    engine, out_dir, worker, rows = args
    input_path = out_dir / f"batch_{worker:02d}.gauss"
    log_path = out_dir / f"batch_{worker:02d}.log"
    input_path.write_text("\n".join(rows) + "\n")
    command = [
        str(engine),
        "--input-format=gauss",
        "--arrow-polynomial",
        "--no-diagram-simplification",
        "--polynomial-method=frontier",
        "--nb-moves-III=0",
        "--nb-unsuccessfull-moves-III=0",
        str(input_path),
    ]
    result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600)
    log_path.write_text(result.stdout)
    if result.returncode or re.search(r"\b(?:TIMEOUT|ERROR)\b", result.stdout):
        raise RuntimeError(f"Knoto-ID batch {worker} failed ({result.returncode}); see {log_path}")
    polynomials = POLY_RE.findall(result.stdout)
    if len(polynomials) != len(rows):
        raise RuntimeError(f"batch {worker}: expected {len(rows)} polynomials, got {len(polynomials)}; see {log_path}")
    for polynomial in polynomials:
        parse_polynomial(polynomial)
    return worker, polynomials


def polynomial_mismatches(edges, polynomials):
    return [(i, a, b, move) for i, (a, b, move) in enumerate(edges) if polynomials[a] != polynomials[b]]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def edge_families(edges):
    counts = {"AddR1": 0, "RemoveR1": 0, "AddR2": 0, "RemoveR2": 0, "R3": 0}
    for _, _, move in edges:
        name = move.split(" ", 1)[0].split("(", 1)[0]
        if name not in counts:
            raise ValueError(f"unknown move family {move!r}")
        counts[name] += 1
    return counts


def engine_version(engine: Path) -> str:
    result = subprocess.run([str(engine), "--version"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    match = re.search(r"Knoto-ID version:\s*(.+)", result.stdout)
    if not match:
        raise RuntimeError(f"cannot identify Knoto-ID version at {engine}")
    return match.group(1).strip()


def build_summary(audit: Path, out_dir: Path, engine: Path, workers: int, diagrams, edges, polynomials):
    mismatches = polynomial_mismatches(edges, polynomials)
    source = Path(__file__).resolve().parents[1] / "src" / "sphere.rs"
    outputs = {name: out_dir / name for name in ("edges.tsv", "diagrams.tsv", "polynomials.tsv")}
    summary = {
        "schema": "spherical-arrow-audit-summary-v1",
        "engine": {"path": str(engine.resolve()), "version": engine_version(engine), "sha256": sha256(engine)},
        "arguments": {
            "audit": str(audit.resolve()),
            "output_directory": str(out_dir.resolve()),
            "workers": workers,
            "knoto_id_flags": CLI_FLAGS,
        },
        "counts": {
            "unique_diagrams": len(diagrams),
            "move_edges": len(edges),
            "edge_families": edge_families(edges),
            "exact_oriented_polynomial_mismatches": len(mismatches),
        },
        "sha256": {
            "sphere_source": sha256(source),
            "raw_audit": sha256(audit),
            **{name.removesuffix(".tsv"): sha256(path) for name, path in outputs.items()},
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary, mismatches


def write_mismatch_file(path: Path, mismatches, polynomials) -> None:
    with path.open("w") as out:
        out.write("edge_index\tsource_id\ttarget_id\tmove\tsource_polynomial\ttarget_polynomial\n")
        for i, a, b, move in mismatches:
            out.write(f"{i}\t{a}\t{b}\t{move}\t{polynomials[a]!r}\t{polynomials[b]!r}\n")


def load_retained(out_dir: Path):
    with (out_dir / "diagrams.tsv").open(newline="") as source:
        rows = list(csv.DictReader(source, delimiter="\t"))
    diagrams = [(row["visits"], row["signs"]) for row in rows]
    if [int(row["id"]) for row in rows] != list(range(len(rows))):
        raise RuntimeError("diagram IDs are not contiguous and ordered")
    with (out_dir / "edges.tsv").open(newline="") as source:
        edge_rows = list(csv.DictReader(source, delimiter="\t"))
    edges = [(int(row["source_id"]), int(row["target_id"]), row["move"]) for row in edge_rows]
    with (out_dir / "polynomials.tsv").open(newline="") as source:
        poly_rows = list(csv.DictReader(source, delimiter="\t"))
    if [int(row["id"]) for row in poly_rows] != list(range(len(diagrams))) or len(poly_rows) != len(diagrams):
        raise RuntimeError("polynomial rows do not match the diagram mapping")
    polynomials = []
    for code, row in zip(diagrams, poly_rows):
        if code != (row["visits"], row["signs"]):
            raise RuntimeError("polynomial diagram mapping differs from diagrams.tsv")
        parsed = parse_polynomial(row["polynomial"])
        if parsed != ast.literal_eval(row["parsed"]):
            raise RuntimeError(f"stored parsed polynomial does not match printed polynomial for diagram {row['id']}")
        polynomials.append(parsed)
    return diagrams, edges, polynomials


def self_test() -> None:
    assert parse_polynomial(" + 1") == (((), 1),)
    assert parse_polynomial(" + A^(-2)*L1 + L12^2") == (
        ((('A', -2), ('L1', 1)), 1),
        ((('L12', 2),), 1),
    )
    for bad in ("", "TIMEOUT", "ERROR: failed", " + Z^2", " + Lx"):
        try:
            parse_polynomial(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"malformed polynomial was accepted: {bad!r}")
    header = AUDIT_HEADER
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "bad.tsv"
        path.write_text(header + "\nnot-a-five-column-row\n")
        try:
            read_edges(path)
        except RuntimeError:
            pass
        else:
            raise AssertionError("malformed audit row was silently skipped")
    different = polynomial_mismatches([(0, 1, "RemoveR1(1)")], [(((), 1),), (((), -1),)])
    assert len(different) == 1, "synthetic unequal polynomials must fail the exact comparison"
    print("negative parser and synthetic mismatch checks passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("audit", type=Path, nargs="?")
    parser.add_argument("out_dir", type=Path, nargs="?")
    parser.add_argument("--engine", type=Path, help="Knoto-ID polynomial_invariant (default: search PATH)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--summary-only", action="store_true", help="recompute hashes/counts from retained audit outputs without rerunning Knoto-ID")
    parser.add_argument("--self-test", action="store_true", help="run fail-closed parser and synthetic-mismatch checks")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.audit is None or args.out_dir is None:
        parser.error("audit and out_dir are required unless --self-test is used")
    if args.engine is None:
        found = shutil.which("polynomial_invariant")
        if found is None:
            parser.error("provide --engine /path/to/Knoto-ID/build/src/polynomial_invariant")
        args.engine = Path(found)
    args.engine = args.engine.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.summary_only:
        raw_diagrams, raw_edges = read_edges(args.audit)
        diagrams, edges, polynomials = load_retained(args.out_dir)
        raw_diagrams_by_id = [None] * len(raw_diagrams)
        for code, diagram_id in raw_diagrams.items():
            raw_diagrams_by_id[diagram_id] = code
        if diagrams != raw_diagrams_by_id or edges != raw_edges:
            raise RuntimeError("retained diagram/edge mappings do not match the raw emitted audit")
        mismatches = polynomial_mismatches(edges, polynomials)
        expected_mismatch_file = args.out_dir / "mismatches.tsv"
        expected_content = "edge_index\tsource_id\ttarget_id\tmove\tsource_polynomial\ttarget_polynomial\n"
        for i, a, b, move in mismatches:
            expected_content += f"{i}\t{a}\t{b}\t{move}\t{polynomials[a]!r}\t{polynomials[b]!r}\n"
        if not expected_mismatch_file.exists() or expected_mismatch_file.read_text() != expected_content:
            raise RuntimeError("retained mismatch report does not match exact polynomial comparison")
        summary, mismatches = build_summary(args.audit, args.out_dir, args.engine, args.workers, diagrams, edges, polynomials)
        print(f"unique diagrams: {summary['counts']['unique_diagrams']}")
        print(f"move edges: {summary['counts']['move_edges']}")
        print(f"exact oriented polynomial mismatches: {len(mismatches)}")
        print(f"summary: {args.out_dir / 'summary.json'}")
        if mismatches:
            raise SystemExit(1)
        return

    diagrams, edges = read_edges(args.audit)
    by_id = [None] * len(diagrams)
    for code, diagram_id in diagrams.items():
        by_id[diagram_id] = code
    (args.out_dir / "diagrams.tsv").write_text(
        "id\tvisits\tsigns\n" + "".join(f"{i}\t{v}\t{s}\n" for i, (v, s) in enumerate(by_id))
    )
    (args.out_dir / "edges.tsv").write_text(
        "source_id\ttarget_id\tmove\n" + "".join(f"{a}\t{b}\t{m}\n" for a, b, m in edges)
    )
    n_workers = max(1, args.workers)
    chunk_size = (len(by_id) + n_workers - 1) // n_workers
    jobs = []
    for worker in range(n_workers):
        chunk = by_id[worker * chunk_size : (worker + 1) * chunk_size]
        if chunk:
            jobs.append((args.engine, args.out_dir, worker, [gauss_line(code) for code in chunk]))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
        futures = [pool.submit(run_batch, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            worker, polynomials = future.result()
            results[worker] = polynomials
    poly_by_id = [None] * len(by_id)
    raw_by_id = [None] * len(by_id)
    for worker, polynomials in results.items():
        start = worker * chunk_size
        poly_by_id[start : start + len(polynomials)] = [parse_polynomial(p) for p in polynomials]
        raw_by_id[start : start + len(polynomials)] = polynomials
    with (args.out_dir / "polynomials.tsv").open("w") as out:
        out.write("id\tvisits\tsigns\tpolynomial\tparsed\n")
        for i, ((visits, signs), parsed, raw) in enumerate(zip(by_id, poly_by_id, raw_by_id)):
            out.write(f"{i}\t{visits}\t{signs}\t{raw}\t{parsed!r}\n")
    mismatches = [(i, a, b, move) for i, (a, b, move) in enumerate(edges) if poly_by_id[a] != poly_by_id[b]]
    write_mismatch_file(args.out_dir / "mismatches.tsv", mismatches, poly_by_id)
    build_summary(args.audit, args.out_dir, args.engine, args.workers, diagrams, edges, poly_by_id)
    print(f"unique diagrams: {len(by_id)}")
    print(f"move edges: {len(edges)}")
    print(f"exact oriented polynomial mismatches: {len(mismatches)}")
    print(f"audit directory: {args.out_dir}")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
