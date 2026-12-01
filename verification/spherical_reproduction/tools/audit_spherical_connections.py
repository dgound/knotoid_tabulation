#!/usr/bin/env python3
"""Independent Arrow-polynomial audit for Rust-verified sphere certificates.

Rust --verify --sphere establishes move legality and exact path replay first.
This script then checks exact oriented Arrow values on every emitted edge and
checks A-inversion orbit equality across the terminal involution and endpoints.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import arrow_polynomial
import verify_spherical_moves as move_audit


CERT_HEADER = "connected-sphere-v1"
CERT_TOPOLOGY = "sphere-v1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_code(text: str, label: str) -> tuple[str, str]:
    """Parse visits|signs|aux-arcs and normalize crossing labels/signs."""
    fields = text.split("|")
    if len(fields) != 3:
        raise ValueError(f"{label}: expected visits|signs|auxiliary-arcs")
    try:
        visits = [int(token) for token in re.split(r"[\s,]+", fields[0].strip()) if token]
        signs = [1 if char == "+" else -1 if char == "-" else 0 for char in fields[1]]
        [int(token) for token in re.split(r"[\s,]+", fields[2].strip()) if token]
    except ValueError as error:
        raise ValueError(f"{label}: malformed integer field") from error
    move_audit.validate_diagram(" ".join(map(str, visits)), fields[1], 0)
    signs_by_label = {i + 1: sign for i, sign in enumerate(signs)}
    labels: dict[int, int] = {}
    canonical_signs: list[int] = []
    canonical_visits: list[int] = []
    for visit in visits:
        old = abs(visit)
        if old not in labels:
            labels[old] = len(labels) + 1
            canonical_signs.append(signs_by_label[old])
        new = labels[old]
        canonical_visits.append(new if visit > 0 else -new)
    return (
        " ".join(map(str, canonical_visits)),
        "".join("+" if sign > 0 else "-" for sign in canonical_signs),
    )


def parse_pair(text: str, label: str) -> tuple[int, int]:
    values = [int(item) for item in text.split(",")]
    if len(values) != 2:
        raise ValueError(f"{label}: expected an integer pair")
    return values[0], values[1]


def parse_quad(text: str, label: str) -> tuple[int, int, int, int]:
    values = [int(item) for item in text.split(",")]
    if len(values) != 4:
        raise ValueError(f"{label}: expected four integers")
    return tuple(values)  # type: ignore[return-value]


def debug_move(text: str) -> str:
    """Convert the Rust certificate move encoding to verifier-auditor syntax."""
    fields = text.split(":")
    kind = fields[0]
    if kind == "r1-" and len(fields) == 2:
        return f"RemoveR1({int(fields[1])})"
    if kind == "r2-" and len(fields) == 3:
        site = parse_quad(fields[1], "RII removal site")
        parse_quad(fields[2], "RII removed labels")
        return f"RemoveR2([{', '.join(map(str, site))}])"
    if kind == "r1+" and len(fields) == 4:
        arc, sign, over = map(int, fields[1:])
        return f"AddR1 {{ arc: {arc}, sign: {sign}, over: {over} }}"
    if kind == "r2+" and len(fields) == 5:
        a = parse_pair(fields[1], "RII first insertion pair")
        b = parse_pair(fields[2], "RII second insertion pair")
        over, region = map(int, fields[3:])
        return f"AddR2 {{ a: {a}, b: {b}, over: {over}, region: {region} }}"
    if kind == "r3" and len(fields) == 3:
        where = [parse_pair(item, "RIII site") for item in fields[1].split(";")]
        triangle = [parse_pair(item, "RIII triangle") for item in fields[2].split(";")]
        if len(where) != 3 or len(triangle) != 3:
            raise ValueError("RIII certificate move must contain three sites and a triangle")
        return f"R3 {{ where_: {where}, triangle: {triangle} }}"
    raise ValueError(f"malformed/unknown certificate move {text!r}")


def read_jobs(path: Path) -> dict[str, tuple[str, str]]:
    jobs = {}
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line:
            raise ValueError(f"jobs line {line_no}: blank line")
        fields = line.split("\t")
        if len(fields) != 3 or not fields[0]:
            raise ValueError(f"jobs line {line_no}: expected job<TAB>source<TAB>target")
        job, source, target = fields
        if job in jobs:
            raise ValueError(f"jobs line {line_no}: duplicate job ID {job!r}")
        jobs[job] = (source, target)
    if not jobs:
        raise ValueError("jobs manifest is empty")
    return jobs


def verify_certificates(
    jobs_path: Path,
    jobs: dict[str, tuple[str, str]],
    cert_dir: Path,
    verifier: Path,
) -> list[dict]:
    certificates = sorted(cert_dir.glob("*.cert"))
    if not certificates:
        raise ValueError(f"no .cert files found in {cert_dir}")
    verified = []
    seen = set()
    for cert in certificates:
        job = cert.stem
        if job not in jobs:
            raise ValueError(f"certificate {cert.name} has no matching jobs row")
        if job in seen:
            raise ValueError(f"duplicate certificate for job {job!r}")
        seen.add(job)
        command = [str(verifier), "--verify", "--sphere", str(jobs_path), job, str(cert)]
        result = subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=300,
        )
        if result.returncode:
            raise RuntimeError(
                f"Rust spherical verifier rejected {cert.name} ({result.returncode}): {result.stdout.strip()}"
            )
        if not result.stdout.startswith(f"verified-sphere-v1\t{job}\t"):
            raise RuntimeError(f"Rust verifier returned an unexpected success line for {job}: {result.stdout!r}")
        verified.append({
            "job": job,
            "certificate": str(cert.resolve()),
            "certificate_sha256": sha256(cert),
            "verifier_stdout": result.stdout.strip(),
            "verifier_command": command,
        })
    return verified


def parse_certificate(
    path: Path,
    job: str,
    source: tuple[str, str],
    target: tuple[str, str],
) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise ValueError(f"{path.name}: empty certificate")
    header = lines[0].split("\t")
    if len(header) != 7 or header[0] != CERT_HEADER or header[1] != job or header[6] != CERT_TOPOLOGY:
        raise ValueError(f"{path.name}: invalid sphere certificate header")
    transform_name = header[2]
    left_terminal = parse_code(header[3], f"{path.name} left terminal")
    right_terminal = parse_code(header[4], f"{path.name} right terminal")
    try:
        declared_steps = int(header[5])
    except ValueError as error:
        raise ValueError(f"{path.name}: invalid declared step count") from error
    if declared_steps < 0:
        raise ValueError(f"{path.name}: negative step count")

    paths: dict[str, list[dict]] = {"L": [], "R": []}
    transform_row = None
    for line_no, line in enumerate(lines[1:], 2):
        fields = line.split("\t")
        if fields[0] == "step":
            if len(fields) != 6 or fields[1] not in paths:
                raise ValueError(f"{path.name}:{line_no}: malformed step row")
            side = fields[1]
            try:
                index = int(fields[2])
            except ValueError as error:
                raise ValueError(f"{path.name}:{line_no}: invalid step index") from error
            if index != len(paths[side]):
                raise ValueError(f"{path.name}:{line_no}: nonconsecutive {side} step index")
            before = parse_code(fields[3], f"{path.name}:{line_no} before")
            after = parse_code(fields[5], f"{path.name}:{line_no} after")
            paths[side].append({
                "job": job,
                "side": side,
                "index": index,
                "before": before,
                "after": after,
                "move": debug_move(fields[4]),
                "encoded_move": fields[4],
            })
        elif fields[0] == "transform":
            if transform_row is not None or len(fields) != 3:
                raise ValueError(f"{path.name}:{line_no}: malformed/duplicate transform row")
            transform_row = (fields[1], parse_code(fields[2], f"{path.name}:{line_no} transform terminal"))
        else:
            raise ValueError(f"{path.name}:{line_no}: unknown certificate row")
    actual_steps = len(paths["L"]) + len(paths["R"])
    if actual_steps != declared_steps:
        raise ValueError(f"{path.name}: declared {declared_steps} steps but parsed {actual_steps}")
    if transform_row != (transform_name, left_terminal):
        raise ValueError(f"{path.name}: transform row does not match header/left terminal")

    for side, initial, terminal in (("L", source, left_terminal), ("R", target, right_terminal)):
        path_steps = paths[side]
        if not path_steps:
            if initial != terminal:
                raise ValueError(f"{path.name}: empty {side} path does not end at its terminal")
            continue
        if path_steps[0]["before"] != initial or path_steps[-1]["after"] != terminal:
            raise ValueError(f"{path.name}: {side} path endpoints differ from job/terminal")
        for prior, step in zip(path_steps, path_steps[1:]):
            if prior["after"] != step["before"]:
                raise ValueError(f"{path.name}: discontinuous {side} path at step {step['index']}")

    return {
        "job": job,
        "transform": transform_name,
        "source": source,
        "target": target,
        "left_terminal": left_terminal,
        "right_terminal": right_terminal,
        "paths": paths,
        "declared_steps": declared_steps,
    }


def audit_connections(args) -> dict:
    for path, label in ((args.jobs, "jobs"), (args.cert_dir, "certificate directory"),
                        (args.verifier, "Rust verifier"), (args.engine, "Arrow engine")):
        if not path.exists():
            raise FileNotFoundError(f"{label} does not exist: {path}")
    if not args.cert_dir.is_dir():
        raise ValueError("certificate directory is not a directory")
    if not args.verifier.is_file() or not args.engine.is_file():
        raise ValueError("verifier and Arrow engine must be files")
    if args.workers < 1:
        raise ValueError("workers must be positive")
    input_pins = {
        "jobs": sha256(args.jobs),
        "verifier": sha256(args.verifier),
        "engine": sha256(args.engine),
    }
    jobs = read_jobs(args.jobs)
    verified = verify_certificates(args.jobs.resolve(), jobs, args.cert_dir, args.verifier.resolve())
    if sha256(args.jobs) != input_pins["jobs"] or sha256(args.verifier) != input_pins["verifier"]:
        raise RuntimeError("jobs manifest or Rust verifier changed during certificate replay")
    parsed_jobs = {
        job: (
            parse_code(source, f"job {job} source"),
            parse_code(target, f"job {job} target"),
        )
        for job, (source, target) in jobs.items()
    }
    engine_version = move_audit.engine_version(args.engine)
    if not engine_version.startswith("1.4"):
        raise ValueError(f"expected Knoto-ID 1.4.x, got {engine_version}")
    parsed = []
    for record in verified:
        job = record["job"]
        cert = Path(record["certificate"])
        if sha256(cert) != record["certificate_sha256"]:
            raise RuntimeError(f"certificate changed after Rust verification: {cert}")
        parsed.append(parse_certificate(cert, job, *parsed_jobs[job]))

    diagrams: dict[tuple[str, str], int] = {}
    roles: dict[int, set[str]] = {}

    def intern(code: tuple[str, str], role: str) -> int:
        diagram_id = diagrams.setdefault(code, len(diagrams))
        roles.setdefault(diagram_id, set()).add(role)
        return diagram_id

    edges = []
    audit_rows = []
    for cert in parsed:
        job = cert["job"]
        source_id = intern(cert["source"], f"{job}:source")
        target_id = intern(cert["target"], f"{job}:target")
        left_id = intern(cert["left_terminal"], f"{job}:left_terminal")
        right_id = intern(cert["right_terminal"], f"{job}:right_terminal")
        for side in ("L", "R"):
            for step in cert["paths"][side]:
                src_id = intern(step["before"], f"{job}:{side}:before:{step['index']}")
                dst_id = intern(step["after"], f"{job}:{side}:after:{step['index']}")
                edge = {**step, "source_id": src_id, "target_id": dst_id}
                edges.append(edge)
        audit_rows.append({
            "job": job,
            "source_id": source_id,
            "target_id": target_id,
            "left_terminal_id": left_id,
            "right_terminal_id": right_id,
            "transform": cert["transform"],
            "left_steps": len(cert["paths"]["L"]),
            "right_steps": len(cert["paths"]["R"]),
        })

    diagrams_by_id = [None] * len(diagrams)
    for code, diagram_id in diagrams.items():
        diagrams_by_id[diagram_id] = code
    n_workers = min(args.workers, max(1, len(diagrams_by_id)))
    chunk_size = max(1, math.ceil(len(diagrams_by_id) / n_workers))
    batches = []
    for worker in range(n_workers):
        chunk = diagrams_by_id[worker * chunk_size : (worker + 1) * chunk_size]
        if chunk:
            rows = [move_audit.gauss_line(code) for code in chunk]
            batches.append((args.engine.resolve(), args.output_dir, worker, rows))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as pool:
        futures = [pool.submit(move_audit.run_batch, batch) for batch in batches]
        for future in concurrent.futures.as_completed(futures):
            worker, polynomials = future.result()
            results[worker] = polynomials

    if sha256(args.jobs) != input_pins["jobs"]:
        raise RuntimeError("jobs manifest changed during Arrow evaluation")
    if sha256(args.verifier) != input_pins["verifier"]:
        raise RuntimeError("Rust verifier binary changed during audit")
    if sha256(args.engine) != input_pins["engine"]:
        raise RuntimeError("Knoto-ID engine changed during Arrow evaluation")
    for record in verified:
        if sha256(Path(record["certificate"])) != record["certificate_sha256"]:
            raise RuntimeError(f"certificate changed during audit: {record['job']}")

    raw_polynomials: list[str | None] = [None] * len(diagrams_by_id)
    for worker, values in results.items():
        start = worker * chunk_size
        raw_polynomials[start : start + len(values)] = values
    if any(value is None for value in raw_polynomials):
        raise RuntimeError("Arrow batches left missing diagram values")
    parsed_polynomials = [move_audit.parse_polynomial(value) for value in raw_polynomials]
    orbit_keys = [arrow_polynomial.orbit_key(value) for value in raw_polynomials]
    orbit_text = [arrow_polynomial.polynomial_key_text(key) for key in orbit_keys]

    mismatches = []
    for edge_no, edge in enumerate(edges):
        src = parsed_polynomials[edge["source_id"]]
        dst = parsed_polynomials[edge["target_id"]]
        if src != dst:
            mismatches.append({
                "edge": edge_no,
                "job": edge["job"],
                "side": edge["side"],
                "step": edge["index"],
                "move": edge["encoded_move"],
                "source_polynomial": raw_polynomials[edge["source_id"]],
                "target_polynomial": raw_polynomials[edge["target_id"]],
            })

    orbit_checks = []
    for row in audit_rows:
        source_key = orbit_keys[row["source_id"]]
        target_key = orbit_keys[row["target_id"]]
        left_key = orbit_keys[row["left_terminal_id"]]
        right_key = orbit_keys[row["right_terminal_id"]]
        orbit_checks.append({
            "job": row["job"],
            "source_terminal_orbit_equal": source_key == left_key,
            "target_terminal_orbit_equal": target_key == right_key,
            "terminal_involution_orbit_equal": left_key == right_key,
            "source_target_orbit_equal": source_key == target_key,
            "source_orbit_key": orbit_text[row["source_id"]],
            "target_orbit_key": orbit_text[row["target_id"]],
            "left_terminal_orbit_key": orbit_text[row["left_terminal_id"]],
            "right_terminal_orbit_key": orbit_text[row["right_terminal_id"]],
        })
    orbit_failures = [
        check for check in orbit_checks
        if not all(check[key] for key in (
            "source_terminal_orbit_equal", "target_terminal_orbit_equal",
            "terminal_involution_orbit_equal", "source_target_orbit_equal",
        ))
    ]

    write_outputs(args.output_dir, diagrams_by_id, roles, raw_polynomials, orbit_text, edges, audit_rows, orbit_checks, mismatches)
    result = {
        "schema": "spherical-connection-arrow-audit-v1",
        "status": "pass" if not mismatches and not orbit_failures else "fail",
        "arguments": {
            "jobs": str(args.jobs.resolve()),
            "certificate_directory": str(args.cert_dir.resolve()),
            "verifier": str(args.verifier.resolve()),
            "engine": str(args.engine.resolve()),
            "workers": n_workers,
            "engine_flags": move_audit.CLI_FLAGS,
        },
        "engine": {
            "version": engine_version,
            "sha256": input_pins["engine"],
        },
        "verifier": {"sha256": input_pins["verifier"]},
        "certificates_verified": verified,
        "counts": {
            "jobs": len(parsed),
            "unique_diagrams": len(diagrams_by_id),
            "move_edges": len(edges),
            "exact_oriented_arrow_mismatches": len(mismatches),
            "A_inversion_orbit_mismatches": len(orbit_failures),
        },
        "hashes": {
            "auditor": sha256(Path(__file__).resolve()),
            "move_auditor": sha256(Path(move_audit.__file__).resolve()),
            "arrow_polynomial_parser": sha256(Path(arrow_polynomial.__file__).resolve()),
            "jobs": input_pins["jobs"],
            "certificates": {record["job"]: record["certificate_sha256"] for record in verified},
            "diagrams_tsv": sha256(args.output_dir / "diagrams.tsv"),
            "edges_tsv": sha256(args.output_dir / "edges.tsv"),
            "polynomials_tsv": sha256(args.output_dir / "polynomials.tsv"),
            "certificate_audit_tsv": sha256(args.output_dir / "certificate_audit.tsv"),
            "orbit_checks_tsv": sha256(args.output_dir / "orbit_checks.tsv"),
            "mismatches_json": sha256(args.output_dir / "mismatches.json"),
        },
        "errors": [
            *[f"Arrow polynomial mismatch on edge {item['edge']} ({item['job']} {item['side']}:{item['step']})" for item in mismatches],
            *[f"A-inversion orbit mismatch for job {item['job']}" for item in orbit_failures],
        ],
        "limitations": [
            "Rust --verify --sphere is the move-legality and path-replay authority.",
            "Arrow equality is an independent invariant audit, not an independent geometry proof.",
        ],
    }
    (args.output_dir / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def write_outputs(out_dir, diagrams, roles, polynomials, orbit_keys, edges, audits, orbit_checks, mismatches):
    with (out_dir / "diagrams.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["id", "visits", "signs", "roles"])
        for i, (visits, signs) in enumerate(diagrams):
            writer.writerow([i, visits, signs, ";".join(sorted(roles[i]))])
    with (out_dir / "edges.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["job", "side", "step", "source_id", "target_id", "move"])
        for edge in edges:
            writer.writerow([edge["job"], edge["side"], edge["index"], edge["source_id"], edge["target_id"], edge["encoded_move"]])
    with (out_dir / "polynomials.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["id", "visits", "signs", "arrow_polynomial", "A_inversion_orbit_key"])
        for i, ((visits, signs), polynomial, orbit) in enumerate(zip(diagrams, polynomials, orbit_keys)):
            writer.writerow([i, visits, signs, polynomial, orbit])
    with (out_dir / "certificate_audit.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["job", "source_id", "target_id", "left_terminal_id", "right_terminal_id", "transform", "left_steps", "right_steps"])
        for row in audits:
            writer.writerow([row[k] for k in ("job", "source_id", "target_id", "left_terminal_id", "right_terminal_id", "transform", "left_steps", "right_steps")])
    with (out_dir / "orbit_checks.tsv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(orbit_checks[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(orbit_checks)
    with (out_dir / "mismatches.json").open("w", encoding="utf-8") as stream:
        json.dump(mismatches, stream, indent=2)
        stream.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--cert-dir", type=Path, required=True, help="one JOB_ID.cert per verified positive job")
    parser.add_argument("--verifier", type=Path, required=True, help="focused gauss_connect binary")
    parser.add_argument("--engine", type=Path, required=True, help="Knoto-ID 1.4.x polynomial_invariant executable")
    parser.add_argument("--output-dir", type=Path, required=True, help="must not already exist")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    args.jobs = args.jobs.resolve()
    args.cert_dir = args.cert_dir.resolve()
    args.verifier = args.verifier.resolve()
    args.engine = args.engine.resolve()
    args.output_dir = args.output_dir.resolve()
    if args.output_dir.exists():
        parser.error("output directory already exists; choose a fresh path")
    args.output_dir.mkdir(parents=True)
    try:
        result = audit_connections(args)
    except Exception as error:
        failure = {
            "schema": "spherical-connection-arrow-audit-v1",
            "status": "error",
            "error": f"{type(error).__name__}: {error}",
            "errors": [f"{type(error).__name__}: {error}"],
        }
        for name in ("jobs", "verifier", "engine"):
            path = getattr(args, name)
            if path.is_file():
                failure.setdefault("hashes", {})[name] = sha256(path)
        cert_dir = getattr(args, "cert_dir", None)
        if cert_dir and cert_dir.is_dir():
            failure.setdefault("hashes", {})["certificates"] = {
                path.name: sha256(path) for path in sorted(cert_dir.glob("*.cert"))
            }
        (args.output_dir / "summary.json").write_text(json.dumps(failure, indent=2, sort_keys=True) + "\n")
        print(failure["error"], file=sys.stderr)
        return 1
    print(json.dumps({"status": result["status"], "counts": result["counts"], "summary": str(args.output_dir / "summary.json")}, sort_keys=True))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
