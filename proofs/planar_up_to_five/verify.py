#!/usr/bin/env python3
"""Run portable, resource-bounded proof verification stages in isolation."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time

MIB = 1024 * 1024
MEMORY = 256 * MIB
CPU = 120
WALL = 120
SUBTREES = ("four_pairs", "primeness")
ACTIVE: subprocess.Popen[bytes] | None = None
STAGE_WALL = WALL


def _set_child_limits() -> None:
    if sys.flags.optimize:
        raise RuntimeError("optimized Python mode disables verification assertions")
    for label, key, cap in (("RLIMIT_AS", resource.RLIMIT_AS, MEMORY),
                            ("RLIMIT_CPU", resource.RLIMIT_CPU, CPU)):
        resource.setrlimit(key, (cap, cap))
        if resource.getrlimit(key) != (cap, cap):
            raise RuntimeError(f"{label} hard limit verification failed")


def _kill_group(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def _on_signal(signum: int, _frame: object) -> None:
    if ACTIVE is not None:
        _kill_group(ACTIVE)
    raise SystemExit(128 + signum)


def _check_limits() -> None:
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Linux required; macOS must use run.sh with the bounded Podman VM")
    if not hasattr(resource, "RLIMIT_AS") or not hasattr(resource, "RLIMIT_CPU"):
        raise RuntimeError("required hard resource limits are unavailable")
    for key, label in ((resource.RLIMIT_AS, "RLIMIT_AS"), (resource.RLIMIT_CPU, "RLIMIT_CPU")):
        soft, hard = resource.getrlimit(key)
        if hard != resource.RLIM_INFINITY and hard < (MEMORY if label == "RLIMIT_AS" else CPU):
            raise RuntimeError(f"inherited {label} hard cap is below the required limit")


def run_stage(work: Path, stage: dict, out: Path, subtree: str, index: int) -> dict:
    name = stage["name"]
    script = stage["script"]
    args = stage.get("args", [])
    expected_outputs = stage.get("expected_outputs", [])
    if (not isinstance(name, str) or not name or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name)
            or not isinstance(script, str)):
        raise ValueError(f"invalid stage metadata in {subtree}/stages.json")
    if not isinstance(args, list) or any(not isinstance(x, str) for x in args):
        raise ValueError(f"stage {name}: args must be strings")
    if not isinstance(expected_outputs, list) or any(not isinstance(x, str) for x in expected_outputs):
        raise ValueError(f"stage {name}: expected_outputs must be relative paths")
    src = (work / script).resolve()
    if not src.is_relative_to(work.resolve()) or not src.is_file():
        raise ValueError(f"stage {name}: script missing or escapes subtree: {script}")
    cwd_value = stage.get("cwd", ".")
    if not isinstance(cwd_value, str):
        raise ValueError(f"stage {name}: cwd must be a relative path")
    cwd = (work / cwd_value).resolve()
    if not cwd.is_relative_to(work.resolve()) or not cwd.is_dir():
        raise ValueError(f"stage {name}: cwd is missing or escapes subtree: {cwd_value}")
    expected_paths = []
    for output in expected_outputs:
        path = (work / output).resolve()
        if not path.is_relative_to(work.resolve()):
            raise ValueError(f"stage {name}: expected output escapes subtree: {output}")
        if path.exists() and path.is_dir():
            raise ValueError(f"stage {name}: expected output is a directory: {output}")
        expected_paths.append((output, path))
    script_in_work = work / src.relative_to(work.resolve())
    log = out / f"{subtree}_{index:02d}_{name}.log"
    cmd = [sys.executable, str(script_in_work), *args]
    started = time.monotonic()
    with log.open("wb") as stream:
        stream.write((f"COMMAND {cmd!r}\nCWD {cwd}\nLIMITS memory={MEMORY} cpu={CPU} wall={STAGE_WALL}\n").encode())
        stream.flush()
        global ACTIVE
        # Remove any prior output copy in the disposable tree so success proves
        # this exact stage freshly regenerated its declared evidence.
        for _, path in expected_paths:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        try:
            child_env = os.environ.copy()
            child_env.pop("PYTHONOPTIMIZE", None)
            child_env["KNOTOID_EXPECT_HARD_LIMITS"] = "1"
            ACTIVE = subprocess.Popen(cmd, cwd=cwd, env=child_env, stdout=stream, stderr=subprocess.STDOUT,
                                      start_new_session=True, preexec_fn=_set_child_limits)
        except ValueError as e:
            return {"name": name, "script": script, "status": "invalid_manifest", "error": str(e)}
        except (OSError, RuntimeError, resource.error, subprocess.SubprocessError) as e:
            stream.write(f"REFUSED: could not establish child limits: {e}\n".encode())
            return {"name": name, "script": script, "status": "refused", "log": log.name}
        try:
            rc = ACTIVE.wait(timeout=STAGE_WALL)
        except subprocess.TimeoutExpired:
            _kill_group(ACTIVE)
            rc = 124
            stream.write(f"\nTIMEOUT: process group killed after {STAGE_WALL} seconds\n".encode())
        finally:
            ACTIVE = None
    elapsed = round(time.monotonic() - started, 3)
    missing = [rel for rel, path in expected_paths if not path.is_file()]
    status = "passed" if rc == 0 and not missing else "failed"
    result = {"name": name, "script": script, "status": status,
              "exit_code": rc, "elapsed_seconds": elapsed, "log": log.name}
    if missing:
        result["missing_expected_outputs"] = missing
    result["fresh_outputs"] = [rel for rel, path in expected_paths if path.is_file()]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("all", *SUBTREES))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    global STAGE_WALL
    if args.self_test:
        STAGE_WALL = 1
    try:
        _check_limits()
    except (RuntimeError, OSError, ValueError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 125
    root = Path(__file__).resolve().parent
    selected = SUBTREES if args.target == "all" else (args.target,)
    if args.output.exists() and not args.output.is_dir():
        print("REFUSED: output path must be a directory", file=sys.stderr)
        return 2
    if args.output.exists() and any(args.output.iterdir()):
        print("REFUSED: output directory must be empty", file=sys.stderr)
        return 2
    args.output.mkdir(parents=True, exist_ok=True)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGHUP, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    results = []
    for subtree in selected:
        manifest = root / subtree / "stages.json"
        if not manifest.is_file():
            results.append({"subtree": subtree, "status": "missing_manifest"})
            break
        try:
            stages = json.loads(manifest.read_text(encoding="utf-8"))
            if not isinstance(stages, list) or not stages:
                raise ValueError("manifest must be a nonempty list")
            with tempfile.TemporaryDirectory(prefix="knotoid-verify-") as temp:
                work = Path(temp) / subtree
                shutil.copytree(root / subtree, work, symlinks=False)
                for i, stage in enumerate(stages, 1):
                    result = run_stage(work, stage, args.output, subtree, i)
                    result["subtree"] = subtree
                    results.append(result)
                    fresh = result.get("fresh_outputs", [])
                    for rel in fresh:
                        item = (work / rel).resolve()
                        if item.is_file() and item.is_relative_to(work.resolve()):
                            dest = args.output / subtree / rel
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(item, dest)
                    if result["status"] != "passed":
                        break
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            results.append({"subtree": subtree, "status": "invalid_manifest", "error": str(e)})
        if results and results[-1].get("status") != "passed":
            break
    summary = {"platform": platform.platform(), "limits": {"address_space_bytes": MEMORY,
               "cpu_seconds_per_stage": CPU, "wall_seconds_per_stage": WALL}, "results": results,
               "status": "passed" if results and all(r.get("status") == "passed" for r in results) else "failed"}
    (args.output / "verification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
