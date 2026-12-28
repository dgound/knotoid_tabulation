#!/usr/bin/env python3
"""Build a pinned, exact-ownership catalogue for shared planar search lookup."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


MAGIC = b"KNOTOID_CHECKPOINT_V2"
HISTORY_PREFIX = "consolidated_target_history_v1="
CONSOLIDATION_HEADER = (
    "class",
    "leader_row",
    "status",
    "minimum_crossings",
    "polynomial_orbit_key",
    "member_rows",
    "representative_anchor_row",
    "representative_kind",
    "representative_gauss_code",
    "competitors",
    "cached_affine",
)
SAFE_FIELD = re.compile(r"[^\t\r\n]+$")


@dataclass(frozen=True)
class Record:
    gc: str
    partition: str
    status: str
    diagnostic: str
    target: str
    affine: str


@dataclass(frozen=True)
class Component:
    class_id: str
    status: str
    partition: str
    member_rows: tuple[int, ...]
    leader_row: int
    representative_anchor_row: int
    representative_kind: str
    representative_gc: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_expected(path: Path, expected: str | None, label: str) -> str:
    actual = sha256_file(path)
    if expected is not None and actual.lower() != expected.lower():
        raise ValueError(f"{label} SHA-256 does not match the expected pin")
    return actual


def read_string(data: bytes, offset: int) -> tuple[str, int]:
    if offset + 8 > len(data):
        raise ValueError("truncated checkpoint string length")
    size = int.from_bytes(data[offset : offset + 8], "little")
    offset += 8
    end = offset + size
    if end > len(data):
        raise ValueError("truncated checkpoint string")
    return data[offset:end].decode("utf-8"), end


def read_u64(data: bytes, offset: int) -> tuple[int, int]:
    if offset + 8 > len(data):
        raise ValueError("truncated checkpoint integer")
    return int.from_bytes(data[offset : offset + 8], "little"), offset + 8


def decode_checkpoint(data: bytes) -> tuple[str, str, int, int, list[Record]]:
    if not data.startswith(MAGIC):
        raise ValueError("checkpoint magic mismatch")
    offset = len(MAGIC)
    source_input, offset = read_string(data, offset)
    settings, offset = read_string(data, offset)
    round_no, offset = read_u64(data, offset)
    stable, offset = read_u64(data, offset)
    count, offset = read_u64(data, offset)
    # Six u64 lengths must fit before allocating the record list.
    if count > (len(data) - offset) // 48:
        raise ValueError("checkpoint record count exceeds remaining bytes")
    records: list[Record] = []
    for _ in range(count):
        fields = []
        for _field in range(6):
            value, offset = read_string(data, offset)
            fields.append(value)
        records.append(Record(*fields))
    if offset != len(data):
        raise ValueError("trailing checkpoint bytes")
    return source_input, settings, round_no, stable, records


def canonical_code(text: str) -> str:
    """Validate checkpoint GC syntax and encode it in the pipe-column format."""
    if text == "empty_diagram":
        return "||0"
    fields = text.split("\t")
    if len(fields) != 3:
        raise ValueError(f"malformed checkpoint Gauss code: {text!r}")
    visits_text, signs, exterior_text = fields

    def parse_ints(value: str, field: str) -> list[int]:
        if not value.strip():
            return []
        result = []
        for token in value.split():
            try:
                result.append(int(token))
            except ValueError as exc:
                raise ValueError(f"invalid {field} integer in {text!r}") from exc
        return result

    visits = parse_ints(visits_text, "crossing visit")
    exterior = parse_ints(exterior_text, "exterior arc")
    if not signs or any(sign not in "+-" for sign in signs):
        if visits or signs:
            raise ValueError(f"invalid crossing signs in {text!r}")
    if len(visits) != 2 * len(signs):
        raise ValueError(f"crossing/sign count mismatch in {text!r}")
    labels: dict[int, set[int]] = {}
    for visit in visits:
        if visit == 0:
            raise ValueError("zero crossing visit")
        labels.setdefault(abs(visit), set()).add(1 if visit > 0 else -1)
    if labels and (set(labels) != set(range(1, len(signs) + 1)) or any(v != {-1, 1} for v in labels.values())):
        raise ValueError(f"crossing labels are not canonical pairs in {text!r}")
    if len(set(exterior)) != len(exterior) or any(x < 0 or x > len(visits) for x in exterior):
        raise ValueError(f"invalid exterior arcs in {text!r}")
    return (
        ",".join(map(str, visits))
        + "|"
        + signs
        + "|"
        + ",".join(map(str, exterior))
    )


def parse_representative(text: str) -> str:
    # Consolidation escapes the internal tab-separated GC as literal \\t so
    # that the TSV row still has its declared number of columns.
    return canonical_code(text.replace("\\t", "\t"))


def history_codes(diagnostic: str) -> list[str]:
    occurrences = diagnostic.count("consolidated_target_history_")
    if occurrences > 1:
        raise ValueError("duplicate saved-history marker")
    if HISTORY_PREFIX not in diagnostic:
        if occurrences:
            raise ValueError("unsupported saved-history format")
        return []
    payload = diagnostic.split(HISTORY_PREFIX, 1)[1]
    if not payload or ";" in payload:
        raise ValueError("malformed saved-history payload")
    decoded = []
    previous = None
    for item in payload.split(","):
        try:
            text = bytes.fromhex(item).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("invalid saved-history encoding") from exc
        if previous is not None and text <= previous:
            raise ValueError("saved-history entries are not strictly ordered")
        previous = text
        decoded.append(canonical_code(text))
    return decoded


def ensure_planar_settings(settings: str) -> None:
    first_settings_line = settings.splitlines()[0] if settings.splitlines() else ""
    setting_tokens = first_settings_line.split()
    if setting_tokens.count("involution=true") != 1 or any(
        token.startswith("involution=") and token != "involution=true" for token in setting_tokens
    ):
        raise ValueError("checkpoint first settings line must enable exactly the all-eight involutions")
    if any("topology=sphere-v1" in line.split() for line in settings.splitlines()):
        raise ValueError("known-diagram catalogue builder supports planar checkpoints only")


def parse_consolidation(path: Path) -> tuple[list[Component], bool]:
    source_lines = path.read_text().splitlines()
    header_index = next(
        (i for i, line in enumerate(source_lines) if line.strip() and not line.startswith("#")),
        None,
    )
    if header_index is None:
        # A valid empty consolidation may contain only metadata comments.
        return [], False
    lines = [source_lines[header_index]]
    for line in source_lines[header_index + 1 :]:
        # Consolidation reports may append a second section (for example
        # imported separation edges) after a comment marker. Only the first
        # table is component ownership data.
        if line.startswith("#"):
            break
        if line.strip():
            lines.append(line)
    reader = csv.DictReader(lines, delimiter="\t")
    if reader.fieldnames is None or not set(CONSOLIDATION_HEADER).issubset(reader.fieldnames):
        raise ValueError("consolidation table header is missing required columns")
    components = []
    classes_seen = set()
    ownership: dict[int, str] = {}
    for line_no, row in enumerate(reader, 2):
        if None in row:
            raise ValueError(f"consolidation row {line_no} has extra columns")
        values = {key: (value or "") for key, value in row.items()}
        class_id = values["class"]
        partition = values["polynomial_orbit_key"]
        status = values["status"]
        if not class_id or not SAFE_FIELD.fullmatch(class_id):
            raise ValueError(f"invalid class ID at consolidation row {line_no}")
        if class_id in classes_seen:
            raise ValueError(f"duplicate class ID {class_id!r}")
        classes_seen.add(class_id)
        if not partition or not SAFE_FIELD.fullmatch(partition):
            raise ValueError(f"invalid partition key at consolidation row {line_no}")
        if not status or not SAFE_FIELD.fullmatch(status):
            raise ValueError(f"invalid component status at consolidation row {line_no}")
        try:
            member_rows = tuple(int(x) for x in values["member_rows"].split(",") if x)
            leader = int(values["leader_row"])
            anchor = int(values["representative_anchor_row"])
        except ValueError as exc:
            raise ValueError(f"invalid member or representative row at consolidation row {line_no}") from exc
        if not member_rows or len(set(member_rows)) != len(member_rows) or any(x < 1 for x in member_rows):
            raise ValueError(f"empty, duplicate, or nonpositive member row at consolidation row {line_no}")
        if leader not in member_rows or anchor not in member_rows:
            raise ValueError(f"invalid leader/representative anchor at consolidation row {line_no}")
        if values["representative_kind"] not in ("source", "component_source", "component_target"):
            raise ValueError(f"invalid representative provenance at consolidation row {line_no}")
        representative = parse_representative(values["representative_gauss_code"])
        for row_id in member_rows:
            previous = ownership.setdefault(row_id, class_id)
            if previous != class_id:
                raise ValueError(f"checkpoint row {row_id} is owned by multiple classes")
        components.append(
            Component(
                class_id=class_id,
                status=status,
                partition=partition,
                member_rows=member_rows,
                leader_row=leader,
                representative_anchor_row=anchor,
                representative_kind=values["representative_kind"],
                representative_gc=representative,
            )
        )
    return components, True


def raw_rows(
    records: list[Record], components: list[Component]
) -> tuple[list[dict[str, str]], dict[str, str], dict[str, list[dict[str, str]]]]:
    candidate_partitions = {c.partition for c in components if c.status == "candidate_prime"}
    selected = [c for c in components if c.partition in candidate_partitions]
    row_owner: dict[int, str] = {}
    for component in components:
        for row_id in component.member_rows:
            if row_id > len(records):
                raise ValueError(f"consolidation member row {row_id} exceeds checkpoint size")
            row = records[row_id - 1]
            if row.partition != component.partition:
                raise ValueError(
                    f"checkpoint row {row_id} partition differs from class {component.class_id}"
                )
            row_owner[row_id] = component.class_id
    if set(row_owner) != set(range(1, len(records) + 1)):
        missing = sorted(set(range(1, len(records) + 1)) - set(row_owner))
        raise ValueError(f"consolidation does not assign every checkpoint row; first missing={missing[:5]}")

    rows: list[dict[str, str]] = []
    representative_ids: dict[str, str] = {}
    diagram_provenance: dict[str, list[dict[str, str]]] = {}
    diagram_ids: set[str] = set()

    def add(component: Component, diagram_id: str, code: str, role: str, row_id: int | None = None) -> None:
        if not diagram_id or not SAFE_FIELD.fullmatch(diagram_id):
            raise ValueError("invalid generated diagram ID")
        if diagram_id in diagram_ids:
            raise ValueError(f"duplicate generated diagram ID {diagram_id!r}")
        diagram_ids.add(diagram_id)
        rows.append(
            {
                "partition": component.partition,
                "component": f"class:{component.class_id}",
                "diagram_id": diagram_id,
                "gc": code,
            }
        )
        diagram_provenance.setdefault(component.class_id, []).append(
            {"diagram_id": diagram_id, "role": role, "checkpoint_row": row_id, "gc": code}
        )

    for component in selected:
        for row_id in component.member_rows:
            record = records[row_id - 1]
            add(
                component,
                f"class-{component.class_id}-row-{row_id}-source",
                canonical_code(record.gc),
                "source",
                row_id,
            )
            if record.target:
                add(
                    component,
                    f"class-{component.class_id}-row-{row_id}-target",
                    canonical_code(record.target),
                    "saved_target",
                    row_id,
                )
            for history_no, code in enumerate(history_codes(record.diagnostic), 1):
                add(
                    component,
                    f"class-{component.class_id}-row-{row_id}-history-{history_no}",
                    code,
                    "target_history",
                    row_id,
                )
        representative_id = f"class-{component.class_id}-representative-row-{component.representative_anchor_row}"
        add(
            component,
            representative_id,
            component.representative_gc,
            "native_representative",
            component.representative_anchor_row,
        )
        representative_ids[component.class_id] = representative_id
    return rows, representative_ids, diagram_provenance


def write_tsv(path: Path, header: Iterable[str], rows: Iterable[Iterable[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(list(header))
        writer.writerows(rows)


def run_orbit_enricher(binary: Path, raw: Path, enriched: Path) -> None:
    subprocess.run(
        [str(binary), "--catalogue-orbits", str(raw), str(enriched)],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def validate_enriched(
    path: Path,
    raw_rows_by_id: list[dict[str, str]],
    representative_ids: dict[str, str],
    diagram_provenance: dict[str, list[dict[str, str]]],
) -> None:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != ["partition", "component", "diagram_id", "gc", "orbit_gc"]:
            raise ValueError("native orbit-enriched catalogue has an unexpected header")
        enriched = list(reader)
    if len(enriched) != len(raw_rows_by_id):
        raise ValueError("native orbit-enriched catalogue row count changed")
    by_id = {row["diagram_id"]: row for row in enriched}
    if len(by_id) != len(enriched):
        raise ValueError("native orbit-enriched catalogue contains duplicate diagram IDs")
    expected_ids = {row["diagram_id"] for row in raw_rows_by_id}
    if set(by_id) != expected_ids:
        raise ValueError("native orbit-enriched catalogue IDs differ from raw catalogue")
    for raw in raw_rows_by_id:
        enriched_row = by_id[raw["diagram_id"]]
        for key in ("partition", "component", "gc"):
            if enriched_row[key] != raw[key]:
                raise ValueError(f"native orbit-enriched catalogue changed {key}")
    owner_by_partition_orbit: dict[tuple[str, str], str] = {}
    for row in enriched:
        owner = row["component"]
        orbit_key = (row["partition"], row["orbit_gc"])
        prior = owner_by_partition_orbit.setdefault(orbit_key, owner)
        if prior != owner:
            raise ValueError(f"exact diagram orbit is claimed by two components: {prior} and {owner}")
    for owner_id, representative_id in representative_ids.items():
        rep = by_id.get(representative_id)
        if rep is None:
            raise ValueError(f"native representative row is missing for class {owner_id}")
        owned_member_ids = {
            item["diagram_id"]
            for item in diagram_provenance[owner_id]
            if item["role"] != "native_representative"
        }
        owned_orbits = {by_id[diagram_id]["orbit_gc"] for diagram_id in owned_member_ids}
        if rep["orbit_gc"] not in owned_orbits:
            raise ValueError(f"representative orbit is not owned by a member of class {owner_id}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--consolidation", type=Path, required=True)
    parser.add_argument("--gauss-connect", type=Path, required=True)
    parser.add_argument("--raw-output", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--expected-checkpoint-sha256")
    parser.add_argument("--expected-consolidation-sha256")
    parser.add_argument("--expected-gauss-connect-sha256")
    args = parser.parse_args(argv)

    paths = [args.checkpoint.resolve(), args.consolidation.resolve(), args.gauss_connect.resolve()]
    if len(set(paths)) != len(paths):
        raise ValueError("checkpoint, consolidation, and binary paths must be distinct")
    checkpoint_sha = check_expected(args.checkpoint, args.expected_checkpoint_sha256, "checkpoint")
    consolidation_sha = check_expected(args.consolidation, args.expected_consolidation_sha256, "consolidation")
    binary_sha = check_expected(args.gauss_connect, args.expected_gauss_connect_sha256, "gauss-connect binary")
    checkpoint_bytes = args.checkpoint.read_bytes()
    source_input, settings, round_no, stable, records = decode_checkpoint(checkpoint_bytes)
    ensure_planar_settings(settings)
    components, has_header = parse_consolidation(args.consolidation)
    if not has_header and components:
        raise ValueError("component rows cannot exist without a consolidation header")
    if not components and records:
        raise ValueError("nonempty checkpoint has a zero-row consolidation table")

    rows, representative_ids, diagram_provenance = raw_rows(records, components)
    raw_path = args.raw_output.resolve()
    enriched_path = args.output.resolve()
    provenance_path = args.provenance.resolve()
    if len({raw_path, enriched_path, provenance_path, *paths}) != 6:
        raise ValueError("input, raw output, enriched output, and provenance paths must be distinct")
    if any(path.exists() for path in (raw_path, enriched_path, provenance_path)):
        raise ValueError("raw output, enriched output, and provenance must be new paths")
    write_tsv(
        raw_path,
        ("partition", "component", "diagram_id", "gc"),
        ((row[k] for k in ("partition", "component", "diagram_id", "gc")) for row in rows),
    )
    run_orbit_enricher(args.gauss_connect, raw_path, enriched_path)
    validate_enriched(enriched_path, rows, representative_ids, diagram_provenance)

    candidate_partitions = {c.partition for c in components if c.status == "candidate_prime"}
    selected = [c for c in components if c.partition in candidate_partitions]
    provenance = {
        "schema": "known-diagram-catalogue-provenance-v1",
        "checkpoint_input_field_sha256": hashlib.sha256(source_input.encode("utf-8")).hexdigest(),
        "checkpoint_sha256": checkpoint_sha,
        "consolidation_sha256": consolidation_sha,
        "gauss_connect_sha256": binary_sha,
        "checkpoint_round": round_no,
        "checkpoint_stable": stable,
        "checkpoint_record_count": len(records),
        "candidate_component_count": sum(c.status == "candidate_prime" for c in components),
        "candidate_partition_count": len(candidate_partitions),
        "included_component_count": len(selected),
        "catalogue_diagram_count": len(rows),
        "catalogue_partition_scope": "all current components in every partition containing a candidate_prime component, including composite components",
        "component_ids": {
            "scope": "the pinned enriched catalogue/database configuration",
            "format": "class:<class_id>",
            "classes": [
                {
                    "class_id": c.class_id,
                    "component_id": f"class:{c.class_id}",
                    "partition": c.partition,
                    "status": c.status,
                    "member_rows": list(c.member_rows),
                    "leader_row": c.leader_row,
                    "representative_anchor_row": c.representative_anchor_row,
                    "representative_kind": c.representative_kind,
                    "diagrams": diagram_provenance[c.class_id],
                }
                for c in selected
            ],
        },
        "raw_catalogue_path": raw_path.name,
        "raw_catalogue_sha256": sha256_file(raw_path),
        "enriched_catalogue_path": enriched_path.name,
        "enriched_catalogue_sha256": sha256_file(enriched_path),
        "ownership_rule": "Only exact current source-row, saved target, saved target-history, and native consolidation representative ownership is included. The invariant partition scopes candidate lookup and never creates component membership.",
    }
    provenance_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = provenance_path.with_name(provenance_path.name + ".tmp")
    temp_path.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp_path, provenance_path)
    print(
        json.dumps(
            {
                "checkpoint_records": len(records),
                "candidate_components": provenance["candidate_component_count"],
                "candidate_partitions": provenance["candidate_partition_count"],
                "included_components": len(selected),
                "catalogue_diagrams": len(rows),
                "catalogue_sha256": provenance["enriched_catalogue_sha256"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, csv.Error) as exc:
        raise SystemExit(f"build_known_diagram_catalogue: {exc}")
