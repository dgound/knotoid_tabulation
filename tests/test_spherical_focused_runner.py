import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "run_spherical_focused_search.py"
spec = importlib.util.spec_from_file_location("spherical_focused_runner", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class FocusedRunnerChecks(unittest.TestCase):
    def test_outcomes_fail_closed_and_sphere_cert_is_parsed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.tsv"
            path.write_text("state_budget\tj1\t100000\t8\n")
            self.assertEqual(runner.parse_outcome(path, "j1", 8)["status"], "state_budget")
            path.write_text("cap_exhausted\tj1\t1000\t8\n")
            self.assertEqual(runner.parse_outcome(path, "j1", 8)["status"], "cap_exhausted")
            path.write_text("unknown\tj1\n")
            self.assertEqual(runner.parse_outcome(path, "j1", 8)["status"], "invalid_output")
            path.write_text("")
            self.assertEqual(runner.parse_outcome(path, "j1", 8)["status"], "empty_output")
            path.write_text(
                "connected-sphere-v1\tj1\tidentity\t||0\t||0\t0\tsphere-v1\n"
                "transform\tidentity\t||0\n"
            )
            result = runner.parse_outcome(path, "j1", 8)
            self.assertEqual((result["status"], result["step_count"]), ("certificate_pending_verification", 0))

    def test_resume_includes_queued_and_interrupted_but_not_finished(self):
        self.assertTrue(runner.resumable("queued", {}, 8))
        self.assertTrue(runner.resumable("interrupted", {}, 8))
        self.assertTrue(runner.resumable("state_budget", {}, 8))
        self.assertFalse(runner.resumable("connected_verified", {}, 8))
        exhausted = {"max_crossings": 8}
        self.assertFalse(runner.resumable("cap_exhausted", exhausted, 8))
        self.assertTrue(runner.resumable("cap_exhausted", exhausted, 10))
        self.assertTrue(runner.resumable("process_error", {}, 8, retry_errors=True))

    def test_state_budget_resume_must_increase_and_all_success_means_verified(self):
        progress = {"j": {"status": "state_budget", "state_budget": 100000}}
        with self.assertRaises(ValueError):
            runner.validate_resume_budget(progress, 100000)
        runner.validate_resume_budget(progress, 200000)
        with self.assertRaisesRegex(ValueError, "cap cannot decrease"):
            runner.validate_resume_limits(8, 7, 100000, 100000, {})
        with self.assertRaisesRegex(ValueError, "budget cannot decrease"):
            runner.validate_resume_limits(8, 10, 100000, 99999, {})
        with self.assertRaises(ValueError):
            runner.validate_resume_limits(8, 10, 100000, 100000, progress)
        runner.validate_resume_limits(8, 10, 100000, 500000, progress)
        self.assertEqual(runner.run_status(["connected_verified", "connected_verified"], 0), "finished_all_jobs")
        self.assertEqual(runner.run_status(["connected_verified", "state_budget"], 0), "finished_with_unresolved")
        self.assertEqual(runner.run_status(["connected_verified", "queued"], 0), "finished_with_errors")
        self.assertEqual(runner.run_status(["process_error"], 1), "finished_with_errors")

    def test_job_seed_is_stable_and_u64_sized(self):
        seed = runner.seed_for("S0052_T0046")
        self.assertEqual(seed, runner.seed_for("S0052_T0046"))
        self.assertGreaterEqual(seed, 0)
        self.assertLess(seed, 1 << 64)


if __name__ == "__main__":
    unittest.main()
