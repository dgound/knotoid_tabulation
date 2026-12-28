#!/usr/bin/env python3
"""Reproduce a fresh raw-to-classifier pipeline using maintained tools.

This driver intentionally starts from Rust-generated raw diagrams and an
explicitly supplied Knoto-ID executable. It never reads historical outputs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import csv as csv_module
import itertools
import math
from pathlib import Path
import shlex
import subprocess
import sys
from datetime import datetime, timezone
ROOT = Path(__file__).resolve().parents[1]
EVALUATOR = ROOT / "tools/evaluate_knotoid_polynomials.py"
sys.path.insert(0, str(ROOT / "tools"))
from arrow_polynomial import orbit_key, polynomial_key_text


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run_stage(name: str, command: list[str], log: Path, env: dict[str, str], stages: list[dict], save) -> None:
    started = datetime.now(timezone.utc).isoformat()
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as out:
        proc = subprocess.run(command, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)
    record = {"stage": name, "command": command, "started_utc": started,
              "finished_utc": datetime.now(timezone.utc).isoformat(),
              "exit_code": proc.returncode, "log": str(log), "log_sha256": sha256(log)}
    stages.append(record)
    save()
    print(json.dumps(record, sort_keys=True), flush=True)
    if proc.returncode:
        raise RuntimeError(f"{name} failed with exit code {proc.returncode}; see {log}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--space", choices=("planar", "spherical"), required=True)
    p.add_argument("--crossings", type=int, required=True, help="maximum raw crossing count")
    p.add_argument("--engine", type=Path, required=True, help="maintained Knoto-ID executable")
    p.add_argument("--dbc-engine", type=Path, help="raw-Gauss DBC adapter required for planar runs")
    p.add_argument("--output-dir", type=Path, required=True, help="must be a new or empty directory")
    p.add_argument("--bin-dir", type=Path, default=ROOT / "target/release")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--invariant-timeout", type=int, default=120, help="Knoto-ID seconds per diagram")
    p.add_argument("--max-rounds", type=int, default=100)
    p.add_argument("--search-depth", type=int, default=1000)
    p.add_argument("--max-crossings", type=int, default=12)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--max-seconds", type=float)
    p.add_argument("--affine-max-size", type=int, default=0,
                   help="planar affine shortcut component-size bound (default: 0)")
    p.add_argument("--rules-budget", type=int, default=0,
                   help="planar local-rule candidate application budget across all templates (default: 0)")
    p.add_argument("--unique", action="store_true")
    return p


def spherical_sidecar(raw: Path, evaluated: Path, prepdir: Path, output: Path,
                      max_crossings: int) -> None:
    """Join fresh evaluator rows to certified sphere reductions, fail closed."""
    metadata_path = Path(str(evaluated) + ".metadata.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    expected = metadata.get("crossing_free")
    if (metadata.get("space") != "spherical" or metadata.get("empty_diagram_check") != "passed"
            or not isinstance(expected, dict) or not expected.get("arrow_orbit_key")):
        raise ValueError("evaluator metadata lacks verified crossing-free spherical key")
    if metadata.get("input_sha256") != sha256(raw) or metadata.get("output_sha256") != sha256(evaluated):
        raise ValueError("evaluator metadata hashes do not match current raw/evaluated files")
    def rows(path: Path):
        with path.open(encoding="utf-8", newline="") as f:
            yield from csv_module.reader(f, delimiter="\t")
    raw_rows = rows(raw)
    eval_rows = rows(evaluated)
    eval_header = next(eval_rows)
    if eval_header != ["source_row", "gauss_code", "crossing_signs", "arrow_polynomial", "arrow_orbit_key", "error"]:
        raise ValueError("unexpected spherical evaluator header")
    source_map = rows(prepdir / "source_map.tsv")
    if next(source_map) != ["source_row", "target_id", "trace"]:
        raise ValueError("unexpected sphere source-map header")
    target_rows = rows(prepdir / "targets.tsv")
    target_header = next(target_rows)
    if target_header != ["id", "visits", "signs", "aux_tail_arcs"]:
        raise ValueError("unexpected sphere targets header")
    targets = {}
    for line_no, row in enumerate(target_rows, 2):
        if len(row) != 4 or row[0] in targets:
            raise ValueError(f"malformed or duplicate spherical target row {line_no}")
        targets[row[0]] = (row[1], row[2])
    expected_key = polynomial_key_text(orbit_key(expected.get("arrow_polynomial", "")))
    if expected_key != expected["arrow_orbit_key"] or expected_key != "1=1/1":
        raise ValueError("crossing-free evaluator polynomial/key verification failed")
    target_keys: dict[str, set[str]] = {k: set() for k in targets}
    target_keys["S000000000"].add(expected["arrow_orbit_key"])
    count = 0
    for count, triple in enumerate(itertools.zip_longest(raw_rows, eval_rows, source_map), 1):
        rawrow, evrow, maprow = triple
        if rawrow is None or evrow is None or maprow is None:
            raise ValueError("raw, evaluator, and source-map row counts differ")
        if len(rawrow) != 2 or len(evrow) != 6 or len(maprow) != 3:
            raise ValueError(f"spherical rows misaligned or malformed at source row {count}")
        if evrow[0] != str(count) or maprow[0] != str(count) or rawrow != evrow[1:3]:
            raise ValueError(f"raw/evaluator/source-map alignment mismatch at row {count}")
        if evrow[5]:
            raise ValueError(f"evaluator error at row {count}: {evrow[5]}")
        if maprow[1] not in targets:
            raise ValueError(f"unknown target id at row {count}: {maprow[1]}")
        computed_key = polynomial_key_text(orbit_key(evrow[3]))
        if computed_key != evrow[4]:
            raise ValueError(f"evaluator arrow key mismatch at source row {count}")
        target_keys[maprow[1]].add(computed_key)
    if count != metadata.get("rows"):
        raise ValueError("evaluator metadata row count does not match the fresh source")
    if targets.get("S000000000") != ("", ""):
        raise ValueError("spherical target inventory lacks canonical zero-crossing target")
    if any(len(keys) > 1 for keys in target_keys.values()):
        raise ValueError("certified reductions grouped rows with unequal polynomial keys")
    if any(not vals for vals in target_keys.values()):
        raise ValueError("a prepared spherical target has no source row")
    body = []
    for ident, (code, signs) in targets.items():
        keys = target_keys[ident]
        key = next(iter(keys))
        # Reparse and canonicalize to reject malformed or noncanonical keys.
        if not key or any(c.isspace() for c in key):
            raise ValueError(f"invalid arrow orbit key for target {ident}")
        body.append((code or "empty_diagram", signs, key))
    if output.exists():
        raise ValueError(f"refusing to overwrite {output}")
    with output.open("x", encoding="utf-8", newline="") as f:
        f.write(f"#schema=knotoid-sphere-factor-invariants-v1\n#source_sha256={sha256(evaluated)}\n#max_crossings={max_crossings}\n")
        writer = csv_module.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["gauss_code", "crossing_signs", "arrow_orbit_key"])
        writer.writerows(body)
    candidates = prepdir / "candidates.tsv"
    with candidates.open("x", encoding="utf-8", newline="") as f:
        writer = csv_module.writer(f, delimiter="\t", lineterminator="\n")
        for code, signs, key in body:
            writer.writerow([code, signs, key, "candidate_prime"])


def classify_mode_options(space: str, affine_max_size: int = 0, rules_budget: int = 0) -> list[str]:
    """Return only options supported by the selected classifier topology."""
    if space == "spherical":
        if affine_max_size or rules_budget:
            raise ValueError("affine and rules settings are planar-only")
        return ["--sphere", "--involution", "--affine-max-size", "0"]
    return ["--involution", "--affine-max-size", str(affine_max_size),
            "--rules-budget", str(rules_budget)]


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.affine_max_size < 0 or args.rules_budget < 0:
        raise SystemExit("--affine-max-size and --rules-budget must be nonnegative")
    if args.space == "spherical" and (args.affine_max_size or args.rules_budget):
        raise SystemExit("--affine-max-size and --rules-budget are planar-only and must be zero for spherical runs")
    if min(args.crossings, args.workers, args.batch_size, args.search_depth, args.max_crossings, args.invariant_timeout) < 1 or args.max_rounds < 0:
        raise SystemExit("crossings, workers, batch-size, search-depth, max-crossings and invariant-timeout must be positive; max-rounds nonnegative")
    if args.max_seconds is not None and (not math.isfinite(args.max_seconds) or args.max_seconds < 0):
        raise SystemExit("--max-seconds must be nonnegative")
    if args.seed < 0:
        raise SystemExit("--seed must be an unsigned integer")
    if args.seed > 2**64 - 1:
        raise SystemExit("--seed must fit an unsigned 64-bit integer")
    if args.crossings > args.max_crossings:
        raise SystemExit("--max-crossings must be at least --crossings (inventory coverage bound)")
    engine = args.engine.resolve()
    dbc_engine = args.dbc_engine.resolve() if args.dbc_engine else None
    bindir = args.bin_dir.resolve()
    out = args.output_dir.resolve()
    if not engine.is_file():
        raise SystemExit(f"Knoto-ID engine not found: {engine}")
    if args.space == "planar" and (dbc_engine is None or not dbc_engine.is_file()):
        raise SystemExit("planar runs require --dbc-engine pointing to the maintained raw-Gauss DBC adapter")
    if not out.exists():
        out.mkdir(parents=True)
    if not out.is_dir() or any(out.iterdir()):
        raise SystemExit(f"output directory must be empty: {out}")
    required = [bindir / "knotoid_gen", bindir / "knotoid", bindir / "sphere_prepare"]
    if any(not p.is_file() for p in required[:2] if args.space == "planar") or any(not p.is_file() for p in required if args.space == "spherical"):
        raise SystemExit(f"required Rust binaries missing from {bindir}; build with cargo build --release --locked --bin knotoid --bin knotoid_gen --bin sphere_prepare")
    evaluator = EVALUATOR
    if not evaluator.is_file():
        raise SystemExit(f"maintained polynomial evaluator not found: {evaluator}")
    (out / "logs").mkdir()
    stages: list[dict] = []
    manifest_path = out / "run.json"
    settings = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    settings.update({"engine": str(engine), "dbc_engine": str(dbc_engine) if dbc_engine else None,
                     "output_dir": str(out), "bin_dir": str(bindir)})
    rust_binaries = [bindir / "knotoid_gen", bindir / "knotoid"]
    if args.space == "spherical":
        rust_binaries.append(bindir / "sphere_prepare")
    manifest = {"schema": "fresh-classification-run-v1", "space": args.space,
                "settings": settings,
                "engine_sha256": sha256(engine), "evaluator_sha256": sha256(EVALUATOR),
                "rust_binary_sha256": {p.name: sha256(p) for p in rust_binaries},
                "dbc_engine_sha256": sha256(dbc_engine) if dbc_engine else None, "stages": stages}
    def save_manifest() -> None:
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    save_manifest()
    env = os.environ.copy()
    env["RAYON_NUM_THREADS"] = str(args.workers)
    raw = out / "raw.tsv"
    generator = [str(bindir / "knotoid_gen"), str(args.crossings), "plane" if args.space == "planar" else "sphere"]
    if args.unique:
        generator.append("unique")
    started = datetime.now(timezone.utc).isoformat()
    genlog = out / "logs/generate.log"
    with raw.open("wb") as f, genlog.open("wb") as log:
        proc = subprocess.run(generator, cwd=ROOT, env=env, stdout=f, stderr=log)
    genrec = {"stage": "generate", "command": generator, "started_utc": started,
              "finished_utc": datetime.now(timezone.utc).isoformat(), "exit_code": proc.returncode,
              "log": str(genlog), "log_sha256": sha256(genlog), "raw_sha256": sha256(raw)}
    stages.append(genrec); save_manifest()
    print(json.dumps(genrec, sort_keys=True), flush=True)
    if proc.returncode:
        raise RuntimeError("generation failed; no classification was run")
    raw_hash = sha256(raw)
    invariants = out / "evaluated.tsv"
    eval_cmd = [sys.executable, str(evaluator), "--input", str(raw), "--space", args.space,
                "--engine", str(engine), "--output", str(invariants), "--workers", str(args.workers),
                "--batch-size", str(args.batch_size), "--timeout", str(args.invariant_timeout)]
    if dbc_engine:
        eval_cmd += ["--dbc-engine", str(dbc_engine)]
    run_stage("evaluate", eval_cmd, out / "logs/evaluate.log", env, stages, save_manifest)
    if not invariants.is_file() or not Path(str(invariants) + ".metadata.json").is_file():
        raise RuntimeError("evaluator did not produce its output and metadata; classification was not run")
    emeta = json.loads(Path(str(invariants) + ".metadata.json").read_text(encoding="utf-8"))
    with raw.open("rb") as raw_file:
        raw_count = sum(1 for _ in raw_file)
    if (emeta.get("input_sha256") != raw_hash or emeta.get("output_sha256") != sha256(invariants)
            or emeta.get("rows") != raw_count or emeta.get("space") != args.space
            or emeta.get("empty_diagram_check") != "passed"):
        raise RuntimeError("evaluator metadata verification failed; no preparation/classification was run")
    if dbc_engine and emeta.get("dbc_engine_sha256") != sha256(dbc_engine):
        raise RuntimeError("evaluator DBC engine hash mismatch; no preparation/classification was run")
    stages[-1]["evaluated_sha256"] = sha256(invariants)
    stages[-1]["metadata_sha256"] = sha256(Path(str(invariants) + ".metadata.json")); save_manifest()
    prepdir = out / "prepared"
    if args.space == "planar":
        run_stage("prepare", [str(bindir / "knotoid"), "prepare", str(invariants), str(prepdir)], out / "logs/prepare.log", env, stages, save_manifest)
        candidates = prepdir / "candidates.tsv"
        factor_cmd = [sys.executable, str(ROOT / "tools/build_factor_invariants.py"), str(invariants),
                      str(out / "factor-invariants.tsv"), "--max-crossings", str(max(0, args.crossings - 1))]
        run_stage("factor-sidecar", factor_cmd, out / "logs/factor-sidecar.log", env, stages, save_manifest)
        sidecar_flag = ["--factor-invariants", str(out / "factor-invariants.tsv")]
    else:
        # sphere_prepare consumes fresh raw inputs and emits certified reductions.
        run_stage("sphere-prepare", [str(bindir / "sphere_prepare"), "--input", str(raw),
                    "--out-dir", str(prepdir), "--max-crossings", str(args.crossings),
                    "--batch-size", str(args.batch_size)], out / "logs/prepare.log", env, stages, save_manifest)
        spherical_sidecar(raw, invariants, prepdir, out / "sphere-factor-invariants.tsv", args.crossings)
        candidates = prepdir / "candidates.tsv"
        sidecar_flag = ["--sphere-factor-invariants", str(out / "sphere-factor-invariants.tsv"), "--sphere"]
    classify = [str(bindir / "knotoid"), "classify", str(candidates), str(args.search_depth),
                str(args.max_crossings), str(args.seed),
                *classify_mode_options(args.space, args.affine_max_size, args.rules_budget),
                "--complete-through", str(args.crossings), "--max-rounds", str(args.max_rounds),
                "--stall-rounds", "0", "--checkpoint", str(out / "classification.checkpoint"),
                "--output", str(out / "classified.tsv"), *sidecar_flag]
    if args.max_seconds is not None:
        classify += ["--max-seconds", str(args.max_seconds)]
    (out / "classification-command.txt").write_text(shlex.join(classify) + "\n", encoding="utf-8")
    run_stage("classify", classify, out / "logs/classify.log", env, stages, save_manifest)
    manifest.update({"raw_sha256": raw_hash, "evaluated_sha256": sha256(invariants),
                     "artifacts": ["raw.tsv", "evaluated.tsv", "evaluated.tsv.metadata.json", "prepared",
                                   "classification.checkpoint", "classified.tsv"]})
    save_manifest()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"reproduce_classification: {exc}", file=sys.stderr)
        raise SystemExit(2)
