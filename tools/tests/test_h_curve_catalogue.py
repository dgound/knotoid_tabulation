"""Check the manuscript's H-curve examples against the planar Atlas."""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class HCurveCatalogueTest(unittest.TestCase):
    def test_pairs_use_the_tabulated_planar_codes(self):
        data = ROOT / "site/data"
        manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
        codes = {}
        for dataset in manifest["datasets"]:
            if dataset["space"] == "planar":
                rows = json.loads((data / dataset["path"]).read_text(encoding="utf-8"))
                codes.update((r["id"], r["gauss"]) for r in rows["records"])

        pairs = json.loads((ROOT / "proofs/h_curve/inputs.json").read_text(encoding="utf-8"))
        self.assertEqual(len(pairs), 107)
        labels = set()
        for pair in pairs:
            left, right = pair["pair"].split("/")
            for side, label in (("A", left), ("B", right)):
                with self.subTest(label=label):
                    self.assertNotIn(label, labels)
                    labels.add(label)
                    entry = pair[side]
                    self.assertEqual(codes[label]["visits"], list(map(int, entry["gauss"].split())))
                    self.assertEqual(codes[label]["signs"], entry["signs"])
                    self.assertEqual(codes[label]["exterior"], list(map(int, entry["exterior"].split())))
        self.assertEqual(sum(label.startswith("5_") for label in labels), 12)
        self.assertEqual(sum(label.startswith("6_") for label in labels), 202)
