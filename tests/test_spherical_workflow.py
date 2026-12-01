import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1] / "tools"


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare = load_tool("compare_spherical_catalogue")
batches = load_tool("run_sphere_batches")


class CatalogueValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.targets = self.root / "targets.tsv"
        self.reference = self.root / "reference.json"
        self.report = self.root / "report.tsv"
        self.targets.write_text("id\tvisits\tsigns\taux_tail_arcs\nA\t-1 1\t+\t0\n")
        self.reference.write_text(json.dumps({"records": [
            {"id": "R1", "gauss": {"visits": [-1, 1], "signs": "+"}}
        ]}))
        self.write_report([("1", "1", "candidate_prime", "1", "1", "1", "-1 1")])

    def tearDown(self):
        self.temp.cleanup()

    def write_report(self, rows):
        header = "class\tleader_row\tstatus\tminimum_crossings\tmember_rows\trepresentative_anchor_row\trepresentative_gauss_code\n"
        self.report.write_text(header + "".join("\t".join(row) + "\n" for row in rows))

    def test_reference_cannot_map_to_composite_class(self):
        self.write_report([("1", "1", "composite", "1", "1", "1", "-1 1")])
        with self.assertRaisesRegex(ValueError, "map to composite"):
            compare.compare(self.report, self.targets, self.reference)

    def test_reference_cannot_map_to_trivial_representative(self):
        self.write_report([("1", "1", "candidate_prime", "0", "1", "1", "\\t\\t")])
        with self.assertRaisesRegex(ValueError, "map to trivial"):
            compare.compare(self.report, self.targets, self.reference)

    def test_duplicate_class_ids_rejected(self):
        self.targets.write_text("id\tvisits\tsigns\taux_tail_arcs\nA\t-1 1\t+\t0\nB\t-1 1\t-\t0\n")
        self.write_report([
            ("1", "1", "candidate_prime", "1", "1", "1", "-1 1"),
            ("1", "2", "candidate_prime", "1", "2", "2", "-1 1"),
        ])
        with self.assertRaisesRegex(ValueError, "duplicate class IDs"):
            compare.compare(self.report, self.targets, self.reference)

    def test_duplicate_reference_orbits_rejected(self):
        self.reference.write_text(json.dumps({"records": [
            {"id": "R1", "gauss": {"visits": [-1, 1], "signs": "+"}},
            {"id": "R2", "gauss": {"visits": [-1, 1], "signs": "+"}},
        ]}))
        with self.assertRaisesRegex(ValueError, "same spherical orbit"):
            compare.compare(self.report, self.targets, self.reference)

    def test_duplicate_reference_names_rejected(self):
        self.reference.write_text(json.dumps({"records": [
            {"id": "R1", "gauss": {"visits": [-1, 1], "signs": "+"}},
            {"id": "R1", "gauss": {"visits": [-1, 1], "signs": "-"}},
        ]}))
        with self.assertRaisesRegex(ValueError, "duplicate named reference"):
            compare.compare(self.report, self.targets, self.reference)


class BatchValidationTests(unittest.TestCase):
    def test_batch_size_and_alignment(self):
        for params in [(-1, 100, 100), (100, -100, 100), (100, 100, 0), (50, 100, 100), (100, 50, 100)]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                batches.validate_batch_parameters(*params)
        batches.validate_batch_parameters(100, 900, 100)

    def test_candidate_rows_must_match_target_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = root / "input.tsv"
            targets = root / "targets.tsv"
            inputs.write_text("row1\nrow2\n")
            targets.write_text("id\tvisits\tsigns\taux\n1\tA\t+\t0\n2\tB\t-\t0\n")
            self.assertEqual(batches.validate_input_target_counts(inputs, targets), 2)
            inputs.write_text("row1\n")
            with self.assertRaisesRegex(ValueError, "candidate input has 1 rows; target TSV has 2 rows"):
                batches.validate_input_target_counts(inputs, targets)

    def test_only_target_round_or_no_active_early_finish_is_accepted(self):
        full = "Stopped: round_budget; completed_rounds=700; classes=2; candidate_prime_classes=1; active_candidate_prime_classes=1; remaining_comparisons=1."
        self.assertEqual(batches.validate_round_result(full, 700, 0), (700, "round_budget", None))
        early = "Stopped: no_active_classes; completed_rounds=650; classes=2; candidate_prime_classes=0; active_candidate_prime_classes=0; remaining_comparisons=0."
        self.assertEqual(batches.validate_round_result(early, 700, 0), (650, "no_active_classes", None))
        bad = "Stopped: round_budget; completed_rounds=650; classes=2; candidate_prime_classes=1; active_candidate_prime_classes=1; remaining_comparisons=1."
        self.assertIsNotNone(batches.validate_round_result(bad, 700, 0)[2])
        unjustified = "Stopped: no_active_classes; completed_rounds=650; classes=2; candidate_prime_classes=1; active_candidate_prime_classes=1; remaining_comparisons=1."
        self.assertIsNotNone(batches.validate_round_result(unjustified, 700, 0)[2])


if __name__ == "__main__":
    unittest.main()
