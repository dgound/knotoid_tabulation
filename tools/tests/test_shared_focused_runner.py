import csv, hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import run_focused_search as runner


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.jobs = self.root / "jobs.tsv"
        self.cat = self.root / "catalogue.tsv"
        self.clients = self.root / "clients.json"
        self.endpoint = self.root / "endpoint.tsv"
        self.codes = {"pair_1": ("1|+|0", "2|+|0"), "pair_2": ("3|+|0", "4|+|0")}
        with self.jobs.open("w") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["job_id", "source_gc", "target_gc"])
            for j, (s, t) in self.codes.items():
                w.writerow([j, s, t])
        rows = [
            ("P", "A", "a", "1|+|0", "1|+|0"),
            ("P", "B", "b", "2|+|0", "2|+|0"),
            ("P", "C", "c", "3|+|0", "3|+|0"),
            ("P", "D", "d", "4|+|0", "4|+|0"),
        ]
        with self.cat.open("w") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["partition", "component", "diagram_id", "gc", "orbit_gc"])
            w.writerows(rows)
        self.clients.write_text(
            json.dumps(
                {
                    "schema": "shared-partition-clients-v1",
                    "clients": {
                        "s42_pair_1": {
                            "job_id": "pair_1",
                            "seed": 42,
                            "partition": "P",
                            "source_component": "A",
                            "source_gc": "1|+|0",
                            "target_component": "B",
                            "target_gc": "2|+|0",
                        },
                        "s42_pair_2": {
                            "job_id": "pair_2",
                            "seed": 42,
                            "partition": "P",
                            "source_component": "C",
                            "source_gc": "3|+|0",
                            "target_component": "D",
                            "target_gc": "4|+|0",
                        },
                    },
                }
            )
        )
        config = hashlib.sha256(
            json.dumps(
                {
                    "schema": "shared-partition-clients-v1",
                    "catalogue_sha256": runner.sha(self.cat),
                    "clients_sha256": runner.sha(self.clients),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        self.endpoint.write_text(
            "schema\tshared-partition-endpoint-v1\naddress\t127.0.0.1\nport\t45678\ntoken\t"
            + "a" * 64
            + "\nconfiguration_sha256\t"
            + config
            + "\npid\t123\ncatalogue_sha256\t"
            + runner.sha(self.cat)
            + "\n"
        )
        self.binary = self.root / "fake_binary.py"
        self.binary.write_text(
            """#!/usr/bin/env python3\nimport csv,pathlib,sys\na=sys.argv[1:]\nif a and a[0]=='--verify':\n rows=list(csv.DictReader(pathlib.Path(a[1]).open(),delimiter='\\t'));assert any(x['job_id']==a[2] for x in rows);assert pathlib.Path(a[3]).exists();raise SystemExit(0)\njobs=pathlib.Path(a[0]);job=a[1];cp=pathlib.Path(a[4]);out=pathlib.Path(a[5]);seed=a[a.index('--seed')+1]\nrows=list(csv.DictReader(jobs.open(),delimiter='\\t'));r=next(x for x in rows if x['job_id']==job)\nif '--resume' not in a:\n cp.write_text('frontier-'+job);out.write_text('state_budget\\t128\\n');raise SystemExit(0)\nout.write_text('connected\\t'+job+'\\n');\nif '--shared-index' in a:\n out.with_suffix('.jobs.tsv').write_text('job_id\\tsource_gc\\ttarget_gc\\n'+job+'_shared_7\\t'+r['source_gc']+'\\t'+r['target_gc']+'\\n')\n"""
        )
        self.binary.chmod(0o755)
        self.legacy = self.root / "legacy.py"
        self.legacy.write_text(
            '#!/usr/bin/env python3\nimport csv,pathlib,sys\nif sys.argv[1]!="--verify":raise SystemExit(1)\nrows=list(csv.DictReader(pathlib.Path(sys.argv[2]).open(),delimiter="\\t"))\nraise SystemExit(0 if any(x["job_id"]==sys.argv[3] for x in rows) and pathlib.Path(sys.argv[4]).exists() else 2)\n'
        )
        self.legacy.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def cmd(self, binary, run, *extra):
        return [
            sys.executable,
            str(TOOLS / "run_focused_search.py"),
            "--binary",
            str(binary),
            "--jobs",
            str(self.jobs),
            "--run-dir",
            str(run),
            "--workers",
            "2",
            "--crossings",
            "16",
            "--states",
            "256",
            "--seed",
            "42",
            "--legacy-verifier",
            str(self.legacy),
            *extra,
        ]

    def test_two_job_config_checks_all_roots(self):
        s = runner.shared_config(
            self.endpoint,
            self.clients,
            self.cat,
            self.codes,
            ["s42_pair_1", "s42_pair_2"],
            42,
        )
        self.assertEqual(set(s["clients"]), set(self.codes))
        bad = json.loads(self.clients.read_text())
        bad["clients"]["s42_pair_2"]["target_gc"] = "1|+|0"
        self.clients.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            runner.shared_config(
                self.endpoint,
                self.clients,
                self.cat,
                self.codes,
                ["s42_pair_1", "s42_pair_2"],
                42,
            )

    def test_resume_from_copies_pinned_frontiers_and_verifies_derived_jobs(self):
        old = self.root / "old"
        new = self.root / "new"
        subprocess.run(
            self.cmd(self.binary, old), check=True, capture_output=True, text=True
        )
        oldmeta = json.loads((old / "progress.json").read_text())
        self.assertEqual(oldmeta["status"], "completed_with_pending")
        subprocess.run(
            self.cmd(
                self.binary,
                new,
                "--resume-from",
                str(old),
                "--shared-index",
                str(self.endpoint),
                "--shared-client-prefix",
                "s42_",
                "--shared-clients",
                str(self.clients),
                "--shared-catalogue",
                str(self.cat),
            ),
            check=True,
            capture_output=True,
            text=True,
        )
        meta = json.loads((new / "progress.json").read_text())
        self.assertEqual(meta["resume_from"]["path"], str(old.resolve()))
        self.assertEqual(set(meta["copied_frontier_sha256"]), set(self.codes))
        for name in self.codes:
            state = meta["jobs"][name]
            self.assertEqual(state["status"], "connected_verified")
            self.assertTrue(state["certificate_job_id"].startswith(name + "_shared_"))
            self.assertEqual(
                state["actual_source_component"], ("A" if name == "pair_1" else "C")
            )
            self.assertEqual(
                state["actual_target_component"], ("B" if name == "pair_1" else "D")
            )
            self.assertEqual(state["source_gc"], self.codes[name][0])
            self.assertEqual(state["target_gc"], self.codes[name][1])
            self.assertIn("derived_jobs_sha256", state)
        self.assertEqual(meta["binary_sha256"], runner.sha(new / "gauss_connect"))
        self.assertEqual(meta["binary_sha256"], runner.sha(self.binary))

    def test_wrong_configuration_and_unpaired_selector_fail_closed(self):
        with self.assertRaises(ValueError):
            runner.shared_config(
                self.endpoint,
                self.clients,
                self.cat,
                self.codes,
                ["s42_pair_1", "s42_pair_2"],
                43,
            )
        proc = subprocess.run(
            self.cmd(self.binary, self.root / "bad", "--shared-client-prefix", "s42_"),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
