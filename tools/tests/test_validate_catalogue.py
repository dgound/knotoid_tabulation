"""Focused schema regression tests for the static catalogue validator."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_catalogue import CatalogueValidator  # noqa: E402


class CatalogueValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.site = Path(self.temp_dir.name) / "site"
        (self.site / "data").mkdir(parents=True)
        (self.site / "assets" / "planar").mkdir(parents=True)
        (self.site / "assets" / "planar" / "seven.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"></svg>\n', encoding="utf-8"
        )
        visits = [value for crossing in range(1, 8) for value in (crossing, -crossing)]
        self.record = {
            "id": "7_1",
            "space": "planar",
            "crossings": 7,
            "status": "candidate_prime",
            "labelColor": "blue",
            "diagram": "assets/planar/seven.svg",
            "gauss": {"visits": visits, "signs": "+-+-+-+", "exterior": [0, 14]},
            "invariants": {"arrow": {"value": None, "source": "test fixture", "match": "exact"}},
            "provenance": {"catalogue": "test fixture"},
            "knotType": False,
            "sphericalRepresentative": False,
        }
        self.write_catalogue([self.record])

    def write_catalogue(self, records: list[dict]) -> None:
        manifest = {
            "schemaVersion": 1,
            "datasets": [{
                "id": "planar-seven",
                "space": "planar",
                "title": "Planar test fixture",
                "path": "planar-seven.json",
                "coverage": {"maxCrossings": 7},
                "invariants": [{"key": "arrow", "label": "Arrow polynomial"}],
            }],
        }
        payload = {"schemaVersion": 1, "records": records}
        (self.site / "data" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (self.site / "data" / "planar-seven.json").write_text(json.dumps(payload), encoding="utf-8")

    def test_accepts_valid_seven_crossing_record_and_nullable_value(self) -> None:
        validator = CatalogueValidator(self.site)
        self.assertTrue(validator.validate(), validator.errors)
        self.assertEqual(validator.records_by_space["planar"], 1)

    def test_rejects_duplicate_space_and_id(self) -> None:
        self.write_catalogue([self.record, dict(self.record)])
        validator = CatalogueValidator(self.site)
        self.assertFalse(validator.validate())
        self.assertTrue(any("Duplicate record ID" in error for error in validator.errors), validator.errors)

    def test_rejects_missing_asset(self) -> None:
        record = {**self.record, "diagram": "assets/planar/missing.svg"}
        self.write_catalogue([record])
        validator = CatalogueValidator(self.site)
        self.assertFalse(validator.validate())
        self.assertTrue(any("asset does not exist" in error for error in validator.errors), validator.errors)

    def test_rejects_malformed_gauss_code(self) -> None:
        record = {**self.record, "gauss": {
            "visits": self.record["gauss"]["visits"][:-1] + [7],
            "signs": "++++++x",
            "exterior": [-1, 15],
        }}
        self.write_catalogue([record])
        validator = CatalogueValidator(self.site)
        self.assertFalse(validator.validate())
        self.assertTrue(any("gauss.visits" in error for error in validator.errors), validator.errors)
        self.assertTrue(any("only + and -" in error for error in validator.errors), validator.errors)
        self.assertTrue(any("exterior entries" in error for error in validator.errors), validator.errors)


if __name__ == "__main__":
    unittest.main()
