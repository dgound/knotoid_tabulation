#!/usr/bin/env python3
"""Validate the static Knotoid Atlas manifest, datasets, and diagram assets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath
from typing import Any


STATUSES = {"prime", "candidate_prime", "not_prime", "composite"}
LABEL_COLORS = {"black", "red", "blue"}
SPACES = {"planar", "spherical"}


class CatalogueValidator:
    def __init__(self, site_root: Path) -> None:
        self.site_root = site_root.resolve()
        self.data_root = self.site_root / "data"
        self.errors: list[str] = []
        self.records_by_space: dict[str, int] = {space: 0 for space in SPACES}
        self.seen_records: set[tuple[str, str]] = set()

    def error(self, message: str) -> None:
        self.errors.append(message)

    @staticmethod
    def read_json(path: Path, context: str) -> Any | None:
        try:
            with path.open("r", encoding="utf-8") as stream:
                return json.load(stream)
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError) as exc:
            return exc

    def validate(self) -> bool:
        manifest_path = self.data_root / "manifest.json"
        manifest = self.read_json(manifest_path, "manifest")
        if manifest is None:
            self.error(f"Missing manifest: {manifest_path}")
            return False
        if isinstance(manifest, Exception):
            self.error(f"Cannot read {manifest_path}: {manifest}")
            return False
        if not isinstance(manifest, dict) or manifest.get("schemaVersion") != 1:
            self.error("data/manifest.json must be an object with schemaVersion 1.")
            return False
        datasets = manifest.get("datasets")
        if not isinstance(datasets, list) or not datasets:
            self.error("data/manifest.json must contain a non-empty datasets array.")
            return False

        dataset_ids: set[str] = set()
        dataset_paths: set[str] = set()
        for index, descriptor in enumerate(datasets):
            context = f"manifest.datasets[{index}]"
            if not isinstance(descriptor, dict):
                self.error(f"{context} must be an object.")
                continue
            dataset_id = descriptor.get("id")
            space = descriptor.get("space")
            path_text = descriptor.get("path")
            if not isinstance(dataset_id, str) or not dataset_id.strip():
                self.error(f"{context}.id must be a non-empty string.")
            elif dataset_id in dataset_ids:
                self.error(f"Duplicate dataset id: {dataset_id}")
            else:
                dataset_ids.add(dataset_id)
            if not isinstance(space, str) or space not in SPACES:
                self.error(f"{context}.space must be planar or spherical.")
            if not isinstance(path_text, str) or not path_text.strip():
                self.error(f"{context}.path must be a non-empty relative path.")
                continue
            relative = PurePosixPath(path_text)
            dataset_path = (self.data_root / Path(*relative.parts)).resolve()
            if relative.is_absolute() or ".." in relative.parts or not dataset_path.is_relative_to(self.data_root.resolve()):
                self.error(f"{context}.path must stay inside data/: {path_text}")
                continue
            if path_text in dataset_paths:
                self.error(f"Duplicate dataset path: {path_text}")
            dataset_paths.add(path_text)
            keys = self._validate_invariant_descriptors(descriptor, context)
            payload = self.read_json(dataset_path, f"dataset {dataset_id or index}")
            if payload is None:
                self.error(f"Missing dataset file: {dataset_path}")
                continue
            if isinstance(payload, Exception):
                self.error(f"Cannot read {dataset_path}: {payload}")
                continue
            if not isinstance(payload, dict) or payload.get("schemaVersion") != 1:
                self.error(f"{path_text} must be an object with schemaVersion 1.")
                continue
            records = payload.get("records")
            if not isinstance(records, list):
                self.error(f"{path_text}.records must be an array.")
                continue
            if space not in SPACES:
                continue
            for record_index, record in enumerate(records):
                self._validate_record(record, space, keys, path_text, record_index)

        return not self.errors

    def _validate_invariant_descriptors(self, descriptor: dict[str, Any], context: str) -> set[str]:
        entries = descriptor.get("invariants")
        if not isinstance(entries, list) or not entries:
            self.error(f"{context}.invariants must be a non-empty array.")
            return set()
        keys: set[str] = set()
        for index, item in enumerate(entries):
            item_context = f"{context}.invariants[{index}]"
            if not isinstance(item, dict):
                self.error(f"{item_context} must be an object.")
                continue
            key, label = item.get("key"), item.get("label")
            if not isinstance(key, str) or not key.strip():
                self.error(f"{item_context}.key must be a non-empty string.")
                continue
            if key in keys:
                self.error(f"{context} repeats invariant key {key!r}.")
            keys.add(key)
            if not isinstance(label, str) or not label.strip():
                self.error(f"{item_context}.label must be a non-empty string.")
        return keys

    def _validate_record(self, record: Any, space: str, invariant_keys: set[str], path_text: str, index: int) -> None:
        context = f"{path_text}.records[{index}]"
        if not isinstance(record, dict):
            self.error(f"{context} must be an object.")
            return
        identifier = record.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            self.error(f"{context}.id must be a non-empty string.")
            return
        actual_space = record.get("space")
        if actual_space != space:
            self.error(f"{context} has space {actual_space!r}; its manifest dataset is {space!r}.")
        duplicate_key = (space, identifier)
        if duplicate_key in self.seen_records:
            self.error(f"Duplicate record ID in {space} space: {identifier}")
        self.seen_records.add(duplicate_key)
        self.records_by_space[space] += 1

        crossings = record.get("crossings")
        if not isinstance(crossings, int) or isinstance(crossings, bool) or crossings < 0:
            self.error(f"{context}.crossings must be a non-negative integer.")
        status = record.get("status")
        if not isinstance(status, str) or status not in STATUSES:
            self.error(f"{context}.status must be one of {', '.join(sorted(STATUSES))}.")
        label_color = record.get("labelColor")
        if not isinstance(label_color, str) or label_color not in LABEL_COLORS:
            self.error(f"{context}.labelColor must be black, red, or blue.")
        for boolean_key in ("knotType", "sphericalRepresentative"):
            if not isinstance(record.get(boolean_key), bool):
                self.error(f"{context}.{boolean_key} must be a boolean.")

        self._validate_diagram(record.get("diagram"), context)
        self._validate_gauss(record.get("gauss"), space, crossings, context)
        self._validate_invariants(record.get("invariants"), invariant_keys, context)
        provenance = record.get("provenance")
        if not isinstance(provenance, dict) or not isinstance(provenance.get("catalogue"), str):
            self.error(f"{context}.provenance must include a catalogue string.")

    def _validate_diagram(self, value: Any, context: str) -> None:
        if not isinstance(value, str) or not value:
            self.error(f"{context}.diagram must be a relative SVG path.")
            return
        relative = PurePosixPath(value)
        resolved = (self.site_root / Path(*relative.parts)).resolve()
        asset_root = (self.site_root / "assets").resolve()
        if relative.is_absolute() or ".." in relative.parts or not relative.parts or relative.parts[0] != "assets":
            self.error(f"{context}.diagram must be rooted inside assets/: {value}")
        elif not resolved.is_relative_to(asset_root):
            self.error(f"{context}.diagram resolves outside assets/: {value}")
        elif not resolved.is_file():
            self.error(f"{context}.diagram asset does not exist: {value}")
        elif resolved.suffix.lower() != ".svg":
            self.error(f"{context}.diagram must reference an SVG asset: {value}")

    def _validate_gauss(self, gauss: Any, space: str, crossings: Any, context: str) -> None:
        if not isinstance(gauss, dict):
            self.error(f"{context}.gauss must be an object.")
            return
        visits, signs = gauss.get("visits"), gauss.get("signs")
        valid_visits = isinstance(visits, list) and all(isinstance(v, int) and not isinstance(v, bool) for v in visits)
        if not valid_visits:
            self.error(f"{context}.gauss.visits must be an array of integers.")
        elif isinstance(crossings, int) and not isinstance(crossings, bool) and crossings >= 0:
            expected = {value for crossing in range(1, crossings + 1) for value in (-crossing, crossing)}
            if len(visits) != 2 * crossings or set(visits) != expected:
                self.error(f"{context}.gauss.visits must contain each of ±1 through ±{crossings} exactly once.")
        if not isinstance(signs, str):
            self.error(f"{context}.gauss.signs must be a string.")
        else:
            if any(sign not in "+-" for sign in signs):
                self.error(f"{context}.gauss.signs may contain only + and -.")
            if isinstance(crossings, int) and not isinstance(crossings, bool) and len(signs) != crossings:
                self.error(f"{context}.gauss.signs length does not match crossings.")
        exterior = gauss.get("exterior")
        if space == "planar" and not isinstance(exterior, list):
            self.error(f"{context}.gauss.exterior must be an array for planar records.")
        elif "exterior" in gauss and not isinstance(exterior, list):
            self.error(f"{context}.gauss.exterior must be an array when present.")
        elif isinstance(exterior, list) and any(not isinstance(value, int) or isinstance(value, bool) for value in exterior):
            self.error(f"{context}.gauss.exterior must contain integers.")
        elif isinstance(exterior, list) and isinstance(crossings, int) and not isinstance(crossings, bool):
            if any(value < 0 or value > 2 * crossings for value in exterior):
                self.error(f"{context}.gauss.exterior entries must be in the range 0..{2 * crossings}.")

    def _validate_invariants(self, invariants: Any, expected_keys: set[str], context: str) -> None:
        if not isinstance(invariants, dict):
            self.error(f"{context}.invariants must be an object.")
            return
        missing = expected_keys - invariants.keys()
        if missing:
            self.error(f"{context}.invariants is missing manifest keys: {', '.join(sorted(missing))}.")
        for key, item in invariants.items():
            if not isinstance(item, dict) or "value" not in item:
                self.error(f"{context}.invariants.{key} must be an object containing value (which may be null).")
                continue
            if item["value"] is not None and not isinstance(item["value"], str):
                self.error(f"{context}.invariants.{key}.value must be text or null.")
            for optional_text in ("source", "match"):
                if optional_text in item and item[optional_text] is not None and not isinstance(item[optional_text], str):
                    self.error(f"{context}.invariants.{key}.{optional_text} must be text or null.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-root", type=Path, default=Path(__file__).resolve().parents[1] / "site", help="Static site directory (default: sibling site/ directory).")
    args = parser.parse_args()
    validator = CatalogueValidator(args.site_root)
    valid = validator.validate()
    if valid:
        counts = ", ".join(f"{space}: {validator.records_by_space[space]}" for space in ("planar", "spherical"))
        print(f"Catalogue valid — {counts} records; all diagram assets exist.")
        return 0
    shown = validator.errors[:100]
    for message in shown:
        print(f"ERROR: {message}", file=sys.stderr)
    if len(validator.errors) > len(shown):
        print(f"ERROR: … and {len(validator.errors) - len(shown)} more validation error(s).", file=sys.stderr)
    print(f"Catalogue invalid — {len(validator.errors)} error(s).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
