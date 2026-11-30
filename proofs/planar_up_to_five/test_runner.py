#!/usr/bin/env python3
"""Small synthetic checks for the bounded verification runner."""
import importlib.util
from pathlib import Path
import resource
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("verify_runner", HERE / "verify.py")
verify = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = verify
SPEC.loader.exec_module(verify)


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    if not sys.platform.startswith("linux"):
        print("SKIP: hard-limit process checks require Linux")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base / "pkg"
        work.mkdir()
        (work / "ok.py").write_text("""import os, resource, sys
from pathlib import Path
assert sys.flags.optimize == 0
assert resource.getrlimit(resource.RLIMIT_AS) == (256 * 1024 * 1024, 256 * 1024 * 1024)
assert resource.getrlimit(resource.RLIMIT_CPU) == (120, 120)
Path('result.json').write_text('{\\\"ok\\\":true}')
try:
    bytearray(384 * 1024 * 1024)
except MemoryError:
    Path('memory_guard.json').write_text('{\\\"limited\\\":true}')
else:
    raise AssertionError('memory allocation escaped the hard cap')
""")
        (work / "sleep.py").write_text("import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(15)'])\ntime.sleep(15)\n")
        (work / "fail.py").write_text("raise SystemExit(7)\n")
        (work / "marker.txt").write_text("source")
        out = base / "out"
        out.mkdir()
        verify._check_limits()
        ok = verify.run_stage(work, {"name": "okay", "script": "ok.py", "cwd": ".",
                                     "expected_outputs": ["result.json", "memory_guard.json"]}, out, "test", 1)
        check(ok["status"] == "passed", "normal stage failed")
        check((work / "result.json").exists(), "generated result did not persist in working copy")
        check((work / "marker.txt").read_text() == "source", "stage mutated unrelated fixture")
        check((work / "memory_guard.json").exists(), "hard address-space limit was not enforced")
        old_wall = verify.STAGE_WALL
        verify.STAGE_WALL = 2
        try:
            timeout = verify.run_stage(work, {"name": "timeout", "script": "sleep.py"}, out, "test", 2)
        finally:
            verify.STAGE_WALL = old_wall
        check(timeout["status"] == "failed" and timeout["exit_code"] == 124, "timeout was not enforced")
        try:
            verify.run_stage(work, {"name": "escape", "script": "ok.py", "cwd": "../"}, out, "test", 3)
        except ValueError:
            pass
        else:
            raise AssertionError("escaping cwd was accepted")
        failed = verify.run_stage(work, {"name": "failed", "script": "fail.py"}, out, "test", 4)
        check(failed["status"] == "failed" and failed["exit_code"] == 7, "stage failure not reported")
        missing = verify.run_stage(work, {"name": "missing", "script": "fail.py",
                                          "expected_outputs": ["never.json"]}, out, "test", 5)
        check(missing["status"] == "failed" and missing["missing_expected_outputs"] == ["never.json"],
              "missing fresh output was not rejected")
        log = (out / "test_02_timeout.log").read_text()
        check("TIMEOUT" in log, "timeout missing from stage log")
        check(not (work / "never.json").exists(), "failed stage created an expected output unexpectedly")
    print("PASS: linux limits, stage execution, isolation, path containment, timeout, logs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
