#!/usr/bin/env python3
"""Run an isolated spherical connection worklist; never edits classifier state.

Planning is the default. Pass --launch to start up to eight one-thread jobs.
Every positive certificate is replayed with the pinned gauss_connect binary.
Bound exhaustion remains unresolved, never a non-equivalence or prime result.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import uuid

PROJECT = Path(__file__).resolve().parents[1]
MAX_WORKERS = 8


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    temp = path.with_name(path.name + f".tmp-{os.getpid()}-{uuid.uuid4().hex}")
    with temp.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def safe_job_id(value: str) -> bool:
    return bool(value) and re.fullmatch(r"[A-Za-z0-9_.-]+", value) is not None


def read_worklist(jobs_path: Path, manifest_path: Path, project_root: Path) -> tuple[list[dict], dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "spherical-focused-worklist-v1":
        raise ValueError("unexpected spherical worklist schema")
    listed = {item.get("job_id"): item for item in manifest.get("jobs", [])}
    rows = []
    seen = set()
    for line_no, line in enumerate(jobs_path.read_text(encoding="utf-8").splitlines(), 1):
        fields = line.split("\t")
        if len(fields) != 3:
            raise ValueError(f"worklist row {line_no} must have exactly three fields")
        job_id, source, target = fields
        if not safe_job_id(job_id) or job_id in seen:
            raise ValueError(f"invalid or duplicate job ID on line {line_no}")
        item = listed.get(job_id)
        if item is None or item.get("source_pipe_token") != source or item.get("target_pipe_token") != target:
            raise ValueError(f"worklist TSV/JSON mismatch for {job_id}")
        seen.add(job_id)
        rows.append({"job_id": job_id, "source_gc": source, "target_gc": target})
    if len(rows) != len(listed) or not rows:
        raise ValueError("worklist TSV and JSON job sets differ or are empty")
    for name, item in manifest.get("inputs", {}).items():
        path = Path(item["path"])
        if not path.is_absolute():
            path = project_root / path
        if not path.is_file() or sha(path) != item.get("sha256"):
            raise ValueError(f"worklist source pin mismatch: {name} ({path})")
    if sha(jobs_path) != manifest["inputs"]["jobs_manifest"]["sha256"]:
        raise ValueError("jobs.tsv hash does not match worklist source manifest")
    return rows, manifest


def seed_for(job_id: str) -> int:
    digest = hashlib.sha256(("knotoid-sphere-focused-v1\0" + job_id).encode()).digest()
    return int.from_bytes(digest[:8], "big")


def certificate_header(path: Path, job_id: str) -> tuple[str, int]:
    first = path.read_text(encoding="utf-8").splitlines()[0].split("\t")
    if len(first) != 7 or first[0] != "connected-sphere-v1" or first[1] != job_id or first[6] != "sphere-v1":
        raise ValueError("successful output lacks a matching connected-sphere-v1 certificate header")
    count = int(first[5])
    if str(count) != first[5]:
        raise ValueError("certificate step count is not canonical")
    steps = sum(line.split("\t", 1)[0] == "step" for line in path.read_text(encoding="utf-8").splitlines()[1:])
    if steps != count:
        raise ValueError("certificate header step count differs from step rows")
    return first[2], count


def parse_outcome(path: Path, job_id: str, cap: int) -> dict:
    if not path.is_file():
        return {"status": "missing_output"}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if not lines:
        return {"status": "empty_output"}
    fields = lines[0].split("\t")
    if fields[0] == "connected-sphere-v1":
        try:
            transform, steps = certificate_header(path, job_id)
        except Exception as e:
            return {"status": "invalid_certificate", "error": str(e)}
        return {"status": "certificate_pending_verification", "transform": transform, "step_count": steps}
    if len(fields) == 4 and fields[0] in {"state_budget", "cap_exhausted"} and fields[1] == job_id:
        try:
            states, result_cap = int(fields[2]), int(fields[3])
        except ValueError:
            return {"status": "invalid_status_output"}
        if result_cap != cap:
            return {"status": "invalid_status_output", "error": "reported crossing cap differs"}
        return {"status": fields[0], "states": states, "crossing_cap": result_cap}
    return {"status": "invalid_output", "first_line": lines[0]}


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def resumable(status: str, item: dict, requested_cap: int, retry_errors: bool = False) -> bool:
    if status == "cap_exhausted":
        return requested_cap > item.get("max_crossings", 0)
    return status in {"queued", "state_budget", "interrupted"} or (
        retry_errors and status in {"process_error", "certificate_rejected"}
    )


def validate_resume_budget(progress: dict, requested: int) -> None:
    pending = [item for item in progress.values() if item.get("status") == "state_budget"]
    if any(requested <= item.get("state_budget", 0) for item in pending):
        raise ValueError("each state_budget job requires a larger state budget to resume")


def validate_resume_limits(previous_cap: int, requested_cap: int, previous_budget: int,
                           requested_budget: int, progress: dict) -> None:
    if requested_cap < previous_cap:
        raise ValueError("resume crossing cap cannot decrease")
    if requested_budget < previous_budget:
        raise ValueError("resume state budget cannot decrease")
    validate_resume_budget(progress, requested_budget)


def run_status(statuses: list[str | None], failures: int) -> str:
    accepted = {"connected_verified", "state_budget", "cap_exhausted"}
    if failures or any(status not in accepted for status in statuses):
        return "finished_with_errors"
    if statuses and all(status == "connected_verified" for status in statuses):
        return "finished_all_jobs"
    return "finished_with_unresolved"


def run_job(job: dict, run_dir: Path, binary: Path, jobs_path: Path, cap: int,
            state_budget: int, prior: dict, resume: bool, lock: threading.Lock,
            progress: dict, run_meta: dict) -> dict:
    job_id = job["job_id"]
    job_dir = run_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    attempts = sorted(job_dir.glob("attempt_[0-9][0-9][0-9][0-9]"))
    attempt_dir = job_dir / f"attempt_{len(attempts) + 1:04d}"
    attempt_dir.mkdir(exist_ok=False)
    checkpoint = job_dir / "frontier.gcs6"
    result = attempt_dir / "result.tsv"
    log = attempt_dir / "search.log"
    seed = seed_for(job_id)
    use_resume = checkpoint.exists()
    command = [str(binary), str(jobs_path), job_id, str(cap), str(state_budget),
               str(checkpoint), str(result), "--seed", str(seed), "--sphere"]
    if use_resume:
        command.append("--resume")
    state = {"status": "running", "runner_pid": os.getpid(), "child_pid": None, "job_id": job_id,
             "attempt": attempt_dir.name, "seed": seed, "max_crossings": cap,
             "state_budget": state_budget, "resumed": use_resume, "command": command,
             "checkpoint": str(checkpoint.relative_to(run_dir))}
    with lock:
        progress[job_id] = state
        run_meta["updated_utc"] = datetime.now(timezone.utc).isoformat()
        atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "jobs": progress,
                                                  "updated_utc": run_meta["updated_utc"]})
        atomic_json(run_dir / "run_metadata.json", run_meta)
    env = os.environ.copy()
    env["RAYON_NUM_THREADS"] = "1"
    try:
        with log.open("x", encoding="utf-8") as f:
            proc = subprocess.Popen(command, cwd=run_dir, env=env, stdout=f,
                                    stderr=subprocess.STDOUT)
            with lock:
                state["child_pid"] = proc.pid
                progress[job_id] = state
                atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "jobs": progress,
                                                          "updated_utc": datetime.now(timezone.utc).isoformat()})
            return_code = proc.wait()
    except Exception as e:
        return_code = None
        launch_error = str(e)
    outcome = parse_outcome(result, job_id, cap)
    if return_code != 0:
        outcome = {"status": "process_error", "returncode": return_code,
                   "reported_outcome": outcome}
        if return_code is None:
            outcome["error"] = launch_error
    elif outcome["status"] == "certificate_pending_verification":
        verifier_command = [str(binary), "--verify", "--sphere", str(jobs_path), job_id, str(result)]
        verified = subprocess.run(verifier_command, cwd=run_dir, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, check=False)
        expected = f"verified-sphere-v1\t{job_id}\t{outcome['transform']}\t{outcome['step_count']}"
        receipt = verified.stdout.rstrip("\r\n")
        outcome.update({"verifier_command": verifier_command,
                        "verifier_exit_code": verified.returncode,
                        "verifier_receipt": receipt,
                        "verifier_receipt_sha256": hashlib.sha256(verified.stdout.encode()).hexdigest()})
        if verified.returncode == 0 and receipt == expected:
            outcome["status"] = "connected_verified"
            outcome["certificate_sha256"] = sha(result)
        else:
            outcome["status"] = "certificate_rejected"
            outcome["verifier_output"] = verified.stdout
    state.update(outcome)
    state.update({"exit_code": return_code, "runner_pid": None, "child_pid": None,
                  "result_sha256": sha(result) if result.is_file() else None,
                  "log_sha256": sha(log),
                  "checkpoint_sha256": sha(checkpoint) if checkpoint.is_file() else None,
                  "binary_sha256": run_meta["binary_sha256"],
                  "jobs_manifest_sha256": run_meta["jobs_manifest_sha256"],
                  "worklist_manifest_sha256": run_meta["worklist_manifest_sha256"],
                  "finished_utc": datetime.now(timezone.utc).isoformat()})
    atomic_json(attempt_dir / "metadata.json", state)
    with lock:
        progress[job_id] = state
        run_meta["updated_utc"] = state["finished_utc"]
        atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "jobs": progress,
                                                  "updated_utc": run_meta["updated_utc"]})
        atomic_json(run_dir / "run_metadata.json", run_meta)
    return state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--worklist-manifest", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, default=PROJECT)
    parser.add_argument("--max-crossings", type=int, default=8)
    parser.add_argument("--state-budget", type=int, default=100000)
    parser.add_argument("--parallel", type=int, default=8)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--launch", action="store_true", help="start jobs; without this flag, only print a validated plan")
    args = parser.parse_args()
    if not 2 <= args.state_budget or not 1 <= args.max_crossings <= 14:
        parser.error("state budget must be >=2 and crossing cap must be 1..14")
    if not 1 <= args.parallel <= MAX_WORKERS:
        parser.error(f"parallel workers must be 1..{MAX_WORKERS}")
    jobs_source = args.jobs.resolve()
    manifest_source = args.worklist_manifest.resolve()
    project_root = args.project_root.resolve()
    binary = (args.binary if args.binary is not None else
              project_root / "focused_sphere" / "gauss_connect").resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        parser.error("--binary must be an executable gauss_connect binary")
    run_dir = args.run_dir.resolve()
    safe_root = (project_root / "focused_sphere" / "runs").resolve()
    if run_dir == safe_root or not run_dir.is_relative_to(safe_root):
        parser.error("--run-dir must be under focused_sphere/runs; classifier state is out of scope")
    try:
        jobs, worklist = read_worklist(jobs_source, manifest_source, project_root)
    except Exception as e:
        parser.error(str(e))
    hashes = {"binary_sha256": sha(binary), "verifier_sha256": sha(binary),
              "jobs_manifest_sha256": sha(jobs_source),
              "worklist_manifest_sha256": sha(manifest_source)}
    plan = []
    for job in jobs:
        command = [str(binary), str(jobs_source), job["job_id"], str(args.max_crossings),
                   str(args.state_budget), f"<run-dir>/jobs/{job['job_id']}/frontier.gcs6",
                   f"<run-dir>/jobs/{job['job_id']}/attempt_XXXX/result.tsv",
                   "--seed", str(seed_for(job["job_id"])), "--sphere"]
        plan.append({"job_id": job["job_id"], "seed": seed_for(job["job_id"]), "command": command})
    if not args.launch:
        print(json.dumps({"status": "validated_plan_only", **hashes, "job_count": len(jobs),
                          "max_crossings": args.max_crossings, "state_budget": args.state_budget,
                          "parallel": args.parallel, "commands": plan}, indent=2, sort_keys=True))
        return 0

    if args.resume:
        if not run_dir.is_dir():
            parser.error("--resume requires an existing run directory")
        meta_path, progress_path = run_dir / "run_metadata.json", run_dir / "progress.json"
        if not meta_path.is_file() or not progress_path.is_file():
            parser.error("run directory lacks atomic metadata files")
        run_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        prior_progress = json.loads(progress_path.read_text(encoding="utf-8"))["jobs"]
        for key, value in hashes.items():
            if run_meta.get(key) != value:
                parser.error(f"resume input hash differs for {key}")
        try:
            validate_resume_limits(run_meta.get("max_crossings", 0), args.max_crossings,
                                   run_meta.get("state_budget", 0), args.state_budget, prior_progress)
        except ValueError as e:
            parser.error(str(e))
        run_meta.setdefault("resume_history", []).append({
            "previous_max_crossings": run_meta.get("max_crossings"),
            "max_crossings": args.max_crossings,
            "previous_state_budget": run_meta.get("state_budget"),
            "state_budget": args.state_budget, "parallel": args.parallel,
            "started_utc": datetime.now(timezone.utc).isoformat()})
        run_meta["max_crossings"] = args.max_crossings
        run_meta["state_budget"] = args.state_budget
        run_meta["parallel_processes"] = args.parallel
        todo = []
        progress = prior_progress
        for job in jobs:
            item = progress.get(job["job_id"], {})
            status = item.get("status", "queued")
            if status == "running":
                pids = [pid for pid in (item.get("runner_pid"), item.get("child_pid")) if pid]
                alive = [pid for pid in pids if pid_alive(pid)]
                if alive:
                    parser.error(f"job {job['job_id']} still has live PID(s) {alive}")
                item["status"] = "interrupted"
            if resumable(item.get("status", "queued"), item, args.max_crossings, args.retry_errors):
                todo.append(job)
    else:
        if run_dir.exists():
            parser.error("new run directory already exists; use --resume or choose a fresh path")
        todo = jobs
        progress = {job["job_id"]: {"status": "queued", "seed": seed_for(job["job_id"])} for job in jobs}
        run_meta = {"schema": "spherical-focused-search-run-v1", "status": "ready_to_launch",
                    **hashes, "binary_path": str(binary), "jobs_path": str(jobs_source),
                    "worklist_manifest_path": str(manifest_source),
                    "worklist_snapshot_round": worklist.get("snapshot_round"),
                    "source_checkpoint_sha256": worklist["inputs"]["checkpoint"]["sha256"],
                    "worklist_input_hashes": {name: item["sha256"] for name, item in worklist["inputs"].items()},
                    "max_crossings": args.max_crossings, "state_budget": args.state_budget,
                    "parallel_processes": args.parallel, "threads_per_process": 1,
                    "resource_limits": {"cpu": None, "wall_time": None, "memory": None},
                    "sphere": True, "stable_seed_rule": "first 64 bits of sha256(knotoid-sphere-focused-v1\\0job_id)",
                    "meaning": "Positive replayed connections only; bounded exhaustion is unresolved, not negative evidence.",
                    "created_utc": datetime.now(timezone.utc).isoformat()}

    if not todo:
        parser.error("no pending jobs selected for this run/resume")
    if not args.launch:
        print(json.dumps({"status": "validated_resume_plan_only", "todo": [j["job_id"] for j in todo],
                          "run_dir": str(run_dir), "state_budget": args.state_budget}, indent=2))
        return 0

    if not args.resume:
        run_dir.mkdir(parents=True, exist_ok=False)
        archived = run_dir / "inputs"
        archived.mkdir()
        shutil.copy2(jobs_source, archived / "jobs.tsv")
        shutil.copy2(manifest_source, archived / "worklist.json")
        jobs_source = archived / "jobs.tsv"
        hashes["jobs_manifest_sha256"] = sha(jobs_source)
        run_meta["jobs_path"] = str(jobs_source)
        run_meta["jobs_manifest_sha256"] = hashes["jobs_manifest_sha256"]
    else:
        jobs_source = run_dir / "inputs" / "jobs.tsv"
        if not jobs_source.is_file() or sha(jobs_source) != hashes["jobs_manifest_sha256"]:
            parser.error("archived jobs.tsv is missing or changed")
    run_meta["status"] = "running"
    run_meta["updated_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_json(run_dir / "run_metadata.json", run_meta)
    atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "jobs": progress,
                                               "updated_utc": run_meta["updated_utc"]})
    lock = threading.Lock()
    failures = 0
    with ThreadPoolExecutor(max_workers=min(args.parallel, MAX_WORKERS)) as pool:
        futures = {pool.submit(run_job, job, run_dir, binary, jobs_source, args.max_crossings,
                               args.state_budget, progress.get(job["job_id"], {}), args.resume,
                               lock, progress, run_meta): job for job in todo}
        for future in as_completed(futures):
            job = futures[future]
            try:
                result = future.result()
            except Exception as e:
                failures += 1
                with lock:
                    progress[job["job_id"]] = {"status": "process_error", "job_id": job["job_id"],
                                               "error": str(e), "seed": seed_for(job["job_id"]),
                                               "binary_sha256": hashes["binary_sha256"],
                                               "jobs_manifest_sha256": hashes["jobs_manifest_sha256"]}
                    atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "jobs": progress,
                                                              "updated_utc": datetime.now(timezone.utc).isoformat()})
                continue
            if result["status"] not in {"connected_verified", "state_budget", "cap_exhausted"}:
                failures += 1
    statuses = [item.get("status") for item in progress.values()]
    run_meta["status"] = run_status(statuses, failures)
    run_meta["updated_utc"] = datetime.now(timezone.utc).isoformat()
    atomic_json(run_dir / "progress.json", {"schema": "sphere-focused-progress-v1", "status": run_meta["status"],
                                               "jobs": progress, "updated_utc": run_meta["updated_utc"]})
    atomic_json(run_dir / "run_metadata.json", run_meta)
    print(json.dumps({"status": run_meta["status"], "run_dir": str(run_dir),
                      "job_statuses": {key: value.get("status") for key, value in progress.items()}}, sort_keys=True))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
