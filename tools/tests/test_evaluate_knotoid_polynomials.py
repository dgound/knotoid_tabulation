import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "evaluate_knotoid_polynomials.py"
spec = importlib.util.spec_from_file_location("evaluator", SCRIPT)
evaluator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluator)


class EvaluatorTests(unittest.TestCase):
    def test_headerless_raw_rows_and_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "raw.tsv"
            p.write_text("1 -1\t+\t2 4\n", encoding="utf-8")
            with p.open(encoding="utf-8", newline="") as f:
                batch, n = evaluator.read_rows(csv.reader(f, delimiter="\t"), "planar", 5, 0)
            self.assertEqual(n, 1)
            self.assertEqual(batch, [(1, "1 -1", "+", "2 4")])
            p.write_text("header\tbad\n", encoding="utf-8")
            with p.open(encoding="utf-8", newline="") as f, self.assertRaises(ValueError):
                evaluator.read_rows(csv.reader(f, delimiter="\t"), "spherical", 1, 0)

    def fake_engine(self, directory, output):
        script = Path(directory) / "engine.py"
        script.write_text("#!/usr/bin/env python3\nimport pathlib,sys\nsrc=pathlib.Path(sys.argv[-1]); out=pathlib.Path(sys.argv[sys.argv.index('--output')+1]); mode=pathlib.Path(__file__).with_suffix('.mode').read_text(); rows=src.read_text().splitlines(); vals=['Polynomial: + 1' for _ in rows];\nif mode=='timeout': vals=['Polynomial: TIMEOUT' for _ in rows]\nif mode=='count': vals=vals[:-1]\nout.write_text('\\n'.join(vals)+'\\n')\n", encoding="utf-8")
        script.chmod(0o755)
        script.with_suffix(".mode").write_text(output, encoding="utf-8")
        return script

    def test_native_protocol_rejects_timeout_and_bad_counts(self):
        with tempfile.TemporaryDirectory() as td:
            batch = [(1, "1 -1", "+", "")]
            engine = self.fake_engine(td, "timeout")
            with self.assertRaisesRegex(RuntimeError, "timed-out"):
                evaluator.invoke(engine, batch, "spherical", "arrow", 2)
            engine.with_suffix(".mode").write_text("count", encoding="utf-8")
            batch.append((2, "2 -2", "+", ""))
            with self.assertRaisesRegex(RuntimeError, "returned 1 lines for 2"):
                evaluator.invoke(engine, batch, "spherical", "arrow", 2)

    def test_orbit_key_is_exact_mirror_normalization(self):
        self.assertEqual(evaluator.polynomial_key_text(evaluator.orbit_key("+ A^2 + L1")),
                         "A^-2=1/1;L1^1=1/1")

    def test_dbc_adapter_receives_planar_fields_and_returns_ordered_rows(self):
        with tempfile.TemporaryDirectory() as td:
            adapter = Path(td) / "dbc"
            adapter.write_text("#!/usr/bin/env python3\nimport pathlib,sys\np=pathlib.Path(sys.argv[sys.argv.index('--input')+1])\nrows=p.read_text().splitlines()\nassert rows == ['-1 1\\t-\\t0 1 2', 'empty_diagram']\nprint('Polynomial: + v')\nprint('Polynomial: + v')\n", encoding="utf-8")
            adapter.chmod(0o755)
            batch = [(1, "-1 1", "-", "0 1 2"), (2, "empty_diagram", "", "")]
            result = evaluator.invoke(adapter, batch, "planar", "dbc", 2, adapter)
            self.assertEqual(result, ["+ v", "+ v"])

    def fake_cli(self, directory, timeout_nonempty=False):
        engine = Path(directory) / "knotoid"
        engine.write_text("#!/usr/bin/env python3\nimport pathlib,sys\na=sys.argv\nsrc=pathlib.Path(a[-1]); text=src.read_text(); out=pathlib.Path(a[a.index('--output')+1]);\nassert '--no-diagram-simplification' in a\nif '--planar' in a: assert '--arrow-polynomial' in a; assert all((x=='empty_diagram' or len(x.split('\\t'))==3) for x in text.splitlines())\nvals=['Polynomial: TIMEOUT' if %s and x!='empty_diagram' else 'Polynomial: + 1' for x in text.splitlines()]\nout.write_text('\\n'.join(vals)+'\\n')\n" % ("True" if timeout_nonempty else "False"), encoding="utf-8")
        engine.chmod(0o755)
        return engine

    def test_cli_preserves_planar_exterior_field_and_flags(self):
        with tempfile.TemporaryDirectory() as td:
            engine = self.fake_cli(td)
            batch = [(1, "-1 1", "-", "0 1 2")]
            self.assertEqual(evaluator.invoke(engine, batch, "planar", "loop", 2), ["+ 1"])

    def test_timeout_does_not_publish_output_or_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            engine = self.fake_cli(td, timeout_nonempty=True)
            source, output = root / "raw.tsv", root / "result.tsv"
            source.write_text("-1 1\t-\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "timed-out"):
                evaluator.main(["--input", str(source), "--space", "spherical", "--engine", str(engine), "--output", str(output)])
            self.assertFalse(output.exists())
            self.assertFalse(output.with_suffix(".tsv.metadata.json").exists())

    def test_parallel_batches_keep_source_row_order(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            engine = self.fake_cli(td)
            source, output = root / "raw.tsv", root / "result.tsv"
            source.write_text("-1 1\t-\n1 -1\t+\n", encoding="utf-8")
            evaluator.main(["--input", str(source), "--space", "spherical", "--engine", str(engine),
                            "--output", str(output), "--workers", "2", "--batch-size", "1"])
            with output.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual([row["source_row"] for row in rows], ["1", "2"])
            import json
            metadata = json.loads(output.with_suffix(".tsv.metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["rows"], 2)


if __name__ == "__main__":
    unittest.main()
