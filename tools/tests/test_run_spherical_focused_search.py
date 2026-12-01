from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import run_spherical_focused_search as runner


class FocusedRunnerPortabilityTests(unittest.TestCase):
    def make_project(self, root: Path) -> tuple[Path, Path, Path]:
        focused = root / "focused_sphere"
        runs = focused / "runs"
        runs.mkdir(parents=True)
        binary = focused / "gauss_connect"
        binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        binary.chmod(0o755)

        jobs = root / "jobs.tsv"
        jobs.write_text("job_1\tsource\ttarget\n", encoding="utf-8")
        digest = hashlib.sha256(jobs.read_bytes()).hexdigest()
        manifest = root / "worklist.json"
        manifest.write_text(json.dumps({
            "schema": "spherical-focused-worklist-v1",
            "jobs": [{
                "job_id": "job_1",
                "source_pipe_token": "source",
                "target_pipe_token": "target",
            }],
            "inputs": {"jobs_manifest": {"path": str(jobs), "sha256": digest}},
        }), encoding="utf-8")
        return binary, jobs, manifest

    def test_external_project_root_supplies_default_binary_and_safe_run_root(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "external-project"
            binary, jobs, manifest = self.make_project(project)
            run_dir = project / "focused_sphere" / "runs" / "case-1"
            args = [
                "runner", "--jobs", str(jobs), "--worklist-manifest", str(manifest),
                "--run-dir", str(run_dir), "--project-root", str(project),
            ]
            output = io.StringIO()
            with patch.object(sys, "argv", args), contextlib.redirect_stdout(output):
                self.assertEqual(runner.main(), 0)

            plan = json.loads(output.getvalue())
            self.assertEqual(plan["status"], "validated_plan_only")
            self.assertEqual(plan["job_count"], 1)
            self.assertEqual(plan["commands"][0]["command"][0], str(binary.resolve()))
            self.assertEqual(plan["binary_sha256"], hashlib.sha256(binary.read_bytes()).hexdigest())

    def test_external_output_and_run_root_itself_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "external-project"
            _, jobs, manifest = self.make_project(project)
            safe_root = project / "focused_sphere" / "runs"
            for run_dir in (Path(temp) / "outside", safe_root):
                args = [
                    "runner", "--jobs", str(jobs), "--worklist-manifest", str(manifest),
                    "--run-dir", str(run_dir), "--project-root", str(project),
                ]
                with self.subTest(run_dir=run_dir), patch.object(sys, "argv", args):
                    with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                        runner.main()
                    self.assertEqual(exc.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
