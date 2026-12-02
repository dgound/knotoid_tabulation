#!/usr/bin/env python3
"""Recompute oriented mirror/rotation columns from pinned evidence inputs.

Search exhaustion is deliberately not interpreted as a negative result.
Additional reviewed negative JSONL inputs may be supplied with --negative-jsonl.
Each JSONL record uses {space,id,operation,status,...}; only status=obstructed
is consumed as a negative certificate.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent


def read_json(path: Path):
    return json.loads(path.read_text())


def read_jsonl(path: Path):
    rows = []
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{n}: {e}") from e
    return rows


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def add_evidence(row, col, value, evidence):
    old = row[col]
    if old != "unknown" and old != value:
        raise ValueError(f"conflict {row['space']} {row['id']} {col}: {old} vs {value}; {evidence}")
    row[col] = value
    row[f"{col}_evidence"].append(evidence)


def normalized_space(s):
    aliases = {"plane": "planar", "planar": "planar", "sphere": "spherical", "spherical": "spherical"}
    try:
        return aliases[s.lower()]
    except (AttributeError, KeyError) as e:
        raise ValueError(f"unknown space {s!r}") from e


def op_column(op):
    s = str(op).lower()
    if s in {"1", "mir", "mirror"}:
        return "mirror"
    if s in {"3", "rot", "rotation"}:
        return "rotation"
    raise ValueError(f"unsupported operation identifier {op!r}; expected mirror=1 or rotation=3")


def ingest_screen(rows, path):
    for d in read_jsonl(path):
        key = (normalized_space(path.name.split("_")[0]), d["id"])
        if key not in rows:
            continue
        for op, val in d.get("operations", {}).items():
            col = op_column(op)
            statuses = []
            def collect(x):
                if isinstance(x, dict):
                    if x.get("status") in {"obstructed", "different"}:
                        statuses.append(x["status"])
                    for child in x.values():
                        collect(child)
                elif isinstance(x, list):
                    for child in x:
                        collect(child)
            collect(val)
            if col and any(s in {"obstructed", "different"} for s in statuses):
                add_evidence(rows[key], col, "no", f"invariant:{path.relative_to(ROOT)}:{op}")


def ingest_optional_negative(rows, path):
    for d in read_jsonl(path):
        if d.get("status") != "obstructed":
            continue
        col = op_column(d.get("operation", d.get("op")))
        if not col:
            continue
        key = (normalized_space(d["space"]), d["id"])
        if key not in rows:
            raise ValueError(f"negative evidence refers to unknown diagram {key}")
        add_evidence(rows[key], col, "no", f"extra-negative:{path.name}:{d.get('parameter', d.get('parameters'))}")


def ingest_extended_prime(rows, path):
    # Format: space/id -> parameters -> parameter -> operation -> status.
    for d in read_jsonl(path):
        key = ("spherical", d["id"]) if d.get("space", "spherical") == "spherical" else (normalized_space(d["space"]), d["id"])
        if key not in rows:
            raise ValueError(f"extended-prime row is absent from catalogue: {key}")
        for parameter, ops in d.get("parameters", {}).items():
            if not isinstance(ops, dict):
                continue
            for op, detail in ops.items():
                col = op_column(op)
                if col and detail.get("status") == "obstructed":
                    add_evidence(rows[key], col, "no", f"extended-prime:{path.relative_to(ROOT)}:{parameter}:{op}")


def ingest_positives(rows):
    base = read_json(ROOT / "theory/positive_basecases.json")
    for d in base["records"]:
        if not d.get("exact_csv_gauss_match"):
            raise ValueError(f"basecase exact row match failed: {d.get('name')}")
        key = (normalized_space(d["space"]), d["name"])
        if key not in rows:
            raise ValueError(f"basecase absent from catalogue: {key}")
        if d.get("rotation_conclusion", {}).get("yes"):
            add_evidence(rows[key], "rotation", "yes", "positive-knot-type-basecases.json")
        if d.get("mirror_conclusion", {}).get("yes"):
            add_evidence(rows[key], "mirror", "yes", "positive-knot-type-basecases.json")

    for run_name in ("identity_50k_20261201", "tier2_identity_200k_cap_n_plus4_20261201"):
        run = ROOT / "search/runs" / run_name
        jobs = run / "jobs"
        if not jobs.exists():
            continue
        for result in jobs.glob("*/result.tsv"):
            first = result.read_text().splitlines()[0] if result.stat().st_size else ""
            if not first.startswith(("verified-oriented-v1\t", "verified-sphere-oriented-v1\t")):
                continue
            parts = first.split("\t")
            if len(parts) < 4:
                raise ValueError(f"malformed positive result: {result}")
            job_id = parts[1]
            m = re.fullmatch(r"(planar|spherical)_(.+)_(rotation|mirror)", job_id)
            if not m:
                raise ValueError(f"unrecognized verified job id {job_id}")
            space, diagram_id, operation = m.groups()
            key = (space, diagram_id)
            if key not in rows:
                raise ValueError(f"positive job absent from catalogue: {key}")
            col = "rotation" if operation == "rotation" else "mirror"
            add_evidence(rows[key], col, "yes", f"verified-search:{result.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--negative-jsonl", action="append", default=[], help="reviewed {space,id,operation,status} negative evidence")
    ap.add_argument("--out", type=Path, default=ROOT / "columns")
    args = ap.parse_args()

    ob = read_json(ROOT / "theory/involution_obstructions.json")
    rows = {}
    for d in ob["records"]:
        key = (normalized_space(d["space"]), d["id"])
        if key in rows:
            raise ValueError(f"duplicate catalogue row {key}")
        rows[key] = {"space": key[0], "id": d["id"], "crossings": d["crossings"], "mirror": "unknown", "rotation": "unknown", "mirror_evidence": [], "rotation_evidence": []}

    for space in ("planar", "spherical"):
        ingest_screen(rows, ROOT / f"invariants/results/{space}_validated_per_diagram.jsonl")
    ingest_screen(rows, ROOT / "invariants/results/conjugation_quandles/planar_per_diagram.jsonl")
    ingest_screen(rows, ROOT / "invariants/results/conjugation_quandles/spherical_per_diagram.jsonl")
    ingest_screen(rows, ROOT / "invariants/results/constant_biquandles/planar_per_diagram.jsonl")
    ingest_screen(rows, ROOT / "invariants/results/constant_biquandles/spherical_per_diagram.jsonl")
    ingest_extended_prime(rows, ROOT / "theory/alexander_extended_primes/results/per_property.jsonl")
    for p in args.negative_jsonl:
        ingest_optional_negative(rows, Path(p))
    ingest_positives(rows)

    args.out.mkdir(parents=True, exist_ok=True)
    output_rows = []
    counts = {}
    for r in sorted(rows.values(), key=lambda x: (x["space"], x["crossings"], x["id"])):
        rot, mir = r["rotation"], r["mirror"]
        r["both"] = "yes" if rot == mir == "yes" else "no" if rot == "no" or mir == "no" else "unknown"
        r["rotatable_but_not_achiral"] = "yes" if rot == "yes" and mir == "no" else "no" if rot == "no" or mir == "yes" else "unknown"
        r["achiral_but_not_rotatable"] = "yes" if mir == "yes" and rot == "no" else "no" if mir == "no" or rot == "yes" else "unknown"
        output_rows.append(r)
        k = (r["space"], r["crossings"])
        c = counts.setdefault(k, {x: 0 for x in ("rows", "mirror_yes", "mirror_no", "mirror_unknown", "rotation_yes", "rotation_no", "rotation_unknown", "both_yes", "both_no", "both_unknown", "rotatable_but_not_achiral_yes", "rotatable_but_not_achiral_unknown", "achiral_but_not_rotatable_yes", "achiral_but_not_rotatable_unknown")})
        c["rows"] += 1
        for col in ("mirror", "rotation", "both", "rotatable_but_not_achiral", "achiral_but_not_rotatable"):
            state = r[col]
            c[f"{col}_{state}"] = c.get(f"{col}_{state}", 0) + 1

    csv_path = args.out / "oriented_symmetry_columns.csv"
    with csv_path.open("w", newline="") as f:
        fields = ["space", "id", "crossings", "mirror", "rotation", "both", "rotatable_but_not_achiral", "achiral_but_not_rotatable", "mirror_evidence", "rotation_evidence"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in output_rows:
            w.writerow({**r, "mirror_evidence": ";".join(r["mirror_evidence"]), "rotation_evidence": ";".join(r["rotation_evidence"])})
    summary = {
        "schema": "oriented-symmetry-columns-v1",
        "interpretation": "no comes only from reviewed invariant obstructions; yes comes from reviewed theory basecases or replay-verified R-move search certificates; bounded search exhaustion remains unknown",
        "source_hashes": {},
        "inputs": [
            "theory/involution_obstructions.json",
            "theory/positive_basecases.json",
            "invariants/results/planar_validated_per_diagram.jsonl",
            "invariants/results/spherical_validated_per_diagram.jsonl",
            "invariants/results/conjugation_quandles/planar_per_diagram.jsonl",
            "invariants/results/conjugation_quandles/spherical_per_diagram.jsonl",
            "invariants/results/constant_biquandles/planar_per_diagram.jsonl",
            "invariants/results/constant_biquandles/spherical_per_diagram.jsonl",
            "invariants/results/constant_biquandles/direct_verification_3_15.json",
            "invariants/provenance.json",
            "theory/alexander_extended_primes/results/per_property.jsonl",
            "search/runs/identity_50k_20261201",
            "search/runs/tier2_identity_200k_cap_n_plus4_20261201",
            *args.negative_jsonl,
        ],
        "rows": len(output_rows),
        "counts_by_space_crossings": [{"space": s, "crossings": n, **c} for (s, n), c in sorted(counts.items())],
        "exclusive_achiral_yes_total": sum(r["achiral_but_not_rotatable"] == "yes" for r in output_rows),
        "outputs": {"csv": csv_path.name},
    }
    for item in summary["inputs"]:
        p = ROOT / item if not Path(item).is_absolute() else Path(item)
        if p.is_file():
            summary["source_hashes"][item] = sha(p)
    for item in ("search/runs/identity_50k_20261201/final_summary.json", "search/runs/tier2_identity_200k_cap_n_plus4_20261201/run_manifest.json", "search/runs/tier2_identity_200k_cap_n_plus4_20261201/status.json", "invariants/results/constant_biquandles/summary.json", "theory/alexander_extended_primes/results/summary.json", "theory/alexander_extended_primes/results/direct_6_86_mirror_verification.json"):
        p = ROOT / item
        if p.is_file():
            summary["source_hashes"][item] = sha(p)
    (args.out / "oriented_symmetry_columns.json").write_text(json.dumps({"summary": summary, "rows": output_rows}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise
