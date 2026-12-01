#!/usr/bin/env python3
"""Rebuild the spherical candidate and factor sidecars from prepared codes and arrow polynomials."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arrow_polynomial import orbit_key, polynomial_key_text  # noqa: E402


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_tsv(path: Path, expected_header: list[str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != expected_header:
            raise ValueError(f"{path}: expected header {expected_header!r}, found {reader.fieldnames!r}")
        return list(reader)


def validate_code(visits: str, signs: str, row_id: str) -> int:
    if not visits.strip() and not signs:
        return 0
    try:
        word = [int(token) for token in visits.split()]
    except ValueError as exc:
        raise ValueError(f"{row_id}: invalid crossing visit") from exc
    if len(word) != 2 * len(signs) or any(char not in "+-" for char in signs):
        raise ValueError(f"{row_id}: crossing visits/signs have inconsistent lengths")
    labels = sorted({abs(item) for item in word})
    if labels != list(range(1, len(signs) + 1)):
        raise ValueError(f"{row_id}: crossing labels are not contiguous")
    if any(word.count(label) != 1 or word.count(-label) != 1 for label in labels):
        raise ValueError(f"{row_id}: each crossing must occur once with each visit sign")
    return len(signs)


def build(targets_path: Path, arrows_path: Path, out_dir: Path) -> dict[str, object]:
    if out_dir.exists():
        if not out_dir.is_dir() or any(out_dir.iterdir()):
            raise FileExistsError(f"refusing to overwrite nonempty output directory: {out_dir}")
    else:
        out_dir.mkdir(parents=True)

    targets = read_tsv(targets_path, ["id", "visits", "signs", "aux_tail_arcs"])
    arrows = read_tsv(arrows_path, ["id", "arrow_polynomial", "mirror_arrow_polynomial", "polynomial_orbit_key", "error"])
    target_ids = [row["id"] for row in targets]
    arrow_ids = [row["id"] for row in arrows]
    if len(set(target_ids)) != len(target_ids) or len(set(arrow_ids)) != len(arrow_ids):
        raise ValueError("target and arrow tables must each have unique IDs")
    if set(target_ids) != set(arrow_ids):
        raise ValueError("target and arrow tables have different ID sets")
    arrow_by_id = {row["id"]: row for row in arrows}

    input_bytes = arrows_path.read_bytes()
    input_sha = digest(input_bytes)
    codes: list[tuple[str, str, str]] = []
    candidate_ids: list[str] = []
    max_crossings = 0
    factor_rows: list[tuple[str, str, str]] = []
    for row in targets:
        row_id = row["id"]
        visits = row["visits"]
        signs = row["signs"]
        count = validate_code(visits, signs, row_id)
        max_crossings = max(max_crossings, count)
        arrow = arrow_by_id[row_id]
        if arrow["error"].strip():
            raise ValueError(f"{row_id}: arrow computation error: {arrow['error']}")
        normalized = polynomial_key_text(orbit_key(arrow["arrow_polynomial"]))
        if normalized != arrow["polynomial_orbit_key"]:
            raise ValueError(f"{row_id}: normalized direct arrow key differs from the stored orbit key")
        shown_visits = visits if visits.strip() else "empty_diagram"
        codes.append((shown_visits, signs, normalized))
        candidate_ids.append(row_id)
        factor_rows.append((shown_visits, signs, normalized))

    candidates_text = "".join(f"{v}\t{s}\t{k}\tcandidate_prime\n" for v, s, k in codes)
    ids_text = "".join(f"{row_id}\n" for row_id in candidate_ids)
    factor_text = (
        "#schema=knotoid-sphere-factor-invariants-v1\n"
        f"#source_sha256={input_sha}\n"
        f"#max_crossings={max_crossings}\n"
        "gauss_code\tcrossing_signs\tarrow_orbit_key\n"
        + "".join(f"{v}\t{s}\t{k}\n" for v, s, k in factor_rows)
    )
    outputs = {
        "candidates.tsv": candidates_text.encode(),
        "candidate_ids.tsv": ids_text.encode(),
        "spherical_factor_invariants.tsv": factor_text.encode(),
    }
    for name, data in outputs.items():
        (out_dir / name).write_bytes(data)
    manifest: dict[str, object] = {
        "schema": "knotoid-spherical-inputs-manifest-v1",
        "targets_sha256": digest(targets_path.read_bytes()),
        "arrow_polynomials_sha256": input_sha,
        "target_rows": len(targets),
        "candidate_rows": len(codes),
        "max_crossings": max_crossings,
        "outputs": {name: {"sha256": digest(data), "bytes": len(data)} for name, data in outputs.items()},
    }
    (out_dir / "spherical_inputs_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, required=True, help="prepared targets.tsv")
    parser.add_argument("--arrows", type=Path, required=True, help="arrow_polynomials.tsv")
    parser.add_argument("--out-dir", type=Path, required=True, help="new or empty output directory; existing files are never overwritten")
    args = parser.parse_args()
    try:
        manifest = build(args.targets, args.arrows, args.out_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
