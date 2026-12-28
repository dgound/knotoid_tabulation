"""Safety checks for the fresh-run orchestration driver."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "reproduce_classification.py"
spec = importlib.util.spec_from_file_location("reproduce_classification", SCRIPT)
driver = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(driver)


class ReproductionDriverTests(unittest.TestCase):
    def test_spherical_command_options_omit_planar_rules_budget(self):
        sphere = driver.classify_mode_options("spherical")
        self.assertIn("--sphere", sphere)
        self.assertIn("--affine-max-size", sphere)
        self.assertNotIn("--rules-budget", sphere)
        self.assertNotIn("--rules-only", sphere)
        self.assertEqual(driver.classify_mode_options("planar"),
                         ["--involution", "--affine-max-size", "0", "--rules-budget", "0"])

    def test_planar_command_options_forward_requested_shortcuts(self):
        self.assertEqual(driver.classify_mode_options("planar", 8, 200),
                         ["--involution", "--affine-max-size", "8", "--rules-budget", "200"])
        with self.assertRaises(ValueError):
            driver.classify_mode_options("spherical", 8, 200)

    def test_sha256_reads_in_chunks(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sample"
            path.write_bytes(b"fresh raw data")
            self.assertEqual(driver.sha256(path), "44296bf08217b7b48a14d2cb40c63c214b6f865ae3290f3d9facee51c02a316e")

    def test_cli_requires_explicit_space_crossings_engine_and_destination(self):
        with self.assertRaises(SystemExit):
            driver.parser().parse_args([])

    def test_failed_stage_raises_with_log_path(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "failure.log"
            with self.assertRaisesRegex(RuntimeError, "see"):
                driver.run_stage("failure", ["/usr/bin/false"], log, {}, [], lambda: None)
            self.assertTrue(log.exists())

    def test_spherical_mapping_checks_alignment_and_conflicts(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            raw = root / "raw.tsv"
            evaluated = root / "evaluated.tsv"
            prep = root / "prepared"
            prep.mkdir()
            raw.write_text("1 -1\t+\n", encoding="utf-8")
            evaluated.write_text(
                "source_row\tgauss_code\tcrossing_signs\tarrow_polynomial\tarrow_orbit_key\terror\n"
                "1\t1 -1\t+\t+ 1\t1=1/1\t\n", encoding="utf-8")
            (evaluated.with_suffix(".tsv.metadata.json")).write_text(json.dumps({
                "space": "spherical", "empty_diagram_check": "passed", "rows": 1,
                "input_sha256": driver.sha256(raw), "output_sha256": driver.sha256(evaluated),
                "crossing_free": {"arrow_polynomial": "+ 1", "arrow_orbit_key": "1=1/1"}}), encoding="utf-8")
            (prep / "source_map.tsv").write_text("source_row\ttarget_id\ttrace\n1\tS000000001\tr1:1\n", encoding="utf-8")
            (prep / "targets.tsv").write_text("id\tvisits\tsigns\taux_tail_arcs\n"
                "S000000000\t\t\t0\nS000000001\t1 -1\t+\t\n", encoding="utf-8")
            output = root / "sidecar.tsv"
            driver.spherical_sidecar(raw, evaluated, prep, output, 1)
            self.assertIn("knotoid-sphere-factor-invariants-v1", output.read_text())
            # Distinct targets stay distinct even when their candidate keys match.
            self.assertEqual(len((prep / "candidates.tsv").read_text().splitlines()), 2)
            # A source map cannot assign a different evaluator row by position.
            (prep / "source_map.tsv").write_text("source_row\ttarget_id\ttrace\n2\tS000000001\tr1:1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "alignment"):
                driver.spherical_sidecar(raw, evaluated, prep, root / "bad.tsv", 1)
            (prep / "source_map.tsv").write_text("source_row\ttarget_id\ttrace\n1\tS000000001\tr1:1\n", encoding="utf-8")
            evaluated.write_text(evaluated.read_text().replace("\t1=1/1\t", "\tA^1=1/1\t"), encoding="utf-8")
            (evaluated.with_suffix(".tsv.metadata.json")).write_text(json.dumps({
                "space": "spherical", "empty_diagram_check": "passed", "rows": 1,
                "input_sha256": driver.sha256(raw), "output_sha256": driver.sha256(evaluated),
                "crossing_free": {"arrow_polynomial": "+ 1", "arrow_orbit_key": "1=1/1"}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "arrow key mismatch"):
                driver.spherical_sidecar(raw, evaluated, prep, root / "bad-key.tsv", 1)
            # A real, internally consistent but wrong key on a row reduced to
            # the empty target must conflict with the independently checked key.
            evaluated.write_text(evaluated.read_text().replace("\tA^1=1/1\t", "\tA^-1=1/1\t").replace("\t+ 1\t", "\t+ A\t"), encoding="utf-8")
            (evaluated.with_suffix(".tsv.metadata.json")).write_text(json.dumps({
                "space": "spherical", "empty_diagram_check": "passed", "rows": 1,
                "input_sha256": driver.sha256(raw), "output_sha256": driver.sha256(evaluated),
                "crossing_free": {"arrow_polynomial": "+ 1", "arrow_orbit_key": "1=1/1"}}), encoding="utf-8")
            (prep / "source_map.tsv").write_text("source_row\ttarget_id\ttrace\n1\tS000000000\tr1:1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unequal polynomial keys"):
                driver.spherical_sidecar(raw, evaluated, prep, root / "bad-empty.tsv", 1)
            # Duplicate target IDs are rejected rather than overwritten by a dict.
            evaluated.write_text(evaluated.read_text().replace("\tA^-1=1/1\t", "\t1=1/1\t").replace("\t+ A\t", "\t+ 1\t"), encoding="utf-8")
            (prep / "source_map.tsv").write_text("source_row\ttarget_id\ttrace\n1\tS000000001\tr1:1\n", encoding="utf-8")
            (evaluated.with_suffix(".tsv.metadata.json")).write_text(json.dumps({
                "space": "spherical", "empty_diagram_check": "passed", "rows": 1,
                "input_sha256": driver.sha256(raw), "output_sha256": driver.sha256(evaluated),
                "crossing_free": {"arrow_polynomial": "+ 1", "arrow_orbit_key": "1=1/1"}}), encoding="utf-8")
            (prep / "targets.tsv").write_text("id\tvisits\tsigns\taux_tail_arcs\n"
                "S000000000\t\t\t0\nS000000001\t1 -1\t+\t\nS000000001\t1 -1\t+\t\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                driver.spherical_sidecar(raw, evaluated, prep, root / "duplicate.tsv", 1)


if __name__ == "__main__":
    unittest.main()
