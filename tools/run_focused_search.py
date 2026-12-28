#!/usr/bin/env python3
"""Run focused planar jobs with optional authenticated shared diagram lookup."""
import argparse, hashlib, json, os, re, shutil, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

CLIENT_SCHEMA = "shared-partition-clients-v1"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize_gc(s):
    if not isinstance(s, str) or s.count("|") != 2 or "\t" in s or "\n" in s:
        raise ValueError("invalid planar Gauss code")
    w, sg, e = s.split("|")
    ints = lambda x: ",".join(str(int(q)) for q in x.replace(",", " ").split())
    return ints(w) + "|" + sg.strip() + "|" + ints(e)


def load_jobs(path):
    rows = path.read_text().splitlines()
    if not rows or rows[0] != "job_id\tsource_gc\ttarget_gc":
        raise ValueError("invalid jobs manifest header")
    jobs = {}
    for row in rows[1:]:
        z = row.split("\t")
        if len(z) != 3 or not re.fullmatch(r"[A-Za-z0-9_-]+", z[0]):
            raise ValueError("invalid jobs row")
        if z[0] in jobs:
            raise ValueError("duplicate job ID")
        jobs[z[0]] = (z[1], z[2])
    return jobs


def endpoint(path):
    rows = Path(path).read_text().splitlines()
    if not rows or rows[0] != "schema\tshared-partition-endpoint-v1":
        raise ValueError("invalid shared endpoint schema")
    vals = {}
    for line in rows[1:]:
        z = line.split("\t")
        if len(z) != 2 or z[0] in vals:
            raise ValueError("invalid endpoint row")
        vals[z[0]] = z[1]
    required = {
        "address",
        "port",
        "token",
        "configuration_sha256",
        "pid",
        "catalogue_sha256",
    }
    if set(vals) != required:
        raise ValueError("endpoint fields mismatch")
    if (
        vals["address"] != "127.0.0.1"
        or not vals["port"].isdigit()
        or not 1 <= int(vals["port"]) <= 65535
    ):
        raise ValueError("endpoint must be localhost with valid port")
    if (
        not re.fullmatch(r"[0-9a-f]{64}", vals["token"])
        or not re.fullmatch(r"[0-9a-f]{64}", vals["configuration_sha256"])
        or not re.fullmatch(r"[0-9a-f]{64}", vals["catalogue_sha256"])
        or not vals["pid"].isdigit()
    ):
        raise ValueError("malformed endpoint pin")
    return vals


def shared_config(
    endpoint_path, clients_path, catalogue_path, job_rows, client_ids, seed
):
    ep = endpoint(endpoint_path)
    cp = Path(clients_path)
    cat = Path(catalogue_path)
    config = json.loads(cp.read_text())
    if config.get("schema") != CLIENT_SCHEMA or not isinstance(
        config.get("clients"), dict
    ):
        raise ValueError("invalid shared clients config")
    byjob = {}
    for client_id in client_ids:
        client = config["clients"].get(client_id)
        if not client:
            raise ValueError("shared client ID not configured")
        job_id = client["job_id"]
        if int(client["seed"]) != seed or job_id not in job_rows:
            raise ValueError("shared client does not match seed/jobs manifest")
        if job_id in byjob:
            raise ValueError("multiple shared clients for one job")
        src, tgt = job_rows[job_id]
        if normalize_gc(client["source_gc"]) != normalize_gc(src) or normalize_gc(
            client["target_gc"]
        ) != normalize_gc(tgt):
            raise ValueError("client roots differ from jobs manifest")
        byjob[job_id] = {"client_id": client_id, "client": client}
    if set(byjob) != set(job_rows):
        raise ValueError("each runner job needs exactly one shared client")
    import hashlib

    config_sha = hashlib.sha256(
        json.dumps(
            {
                "schema": CLIENT_SCHEMA,
                "catalogue_sha256": ep["catalogue_sha256"],
                "clients_sha256": sha(cp),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    if config_sha != ep["configuration_sha256"]:
        raise ValueError("shared endpoint configuration hash mismatch")
    if sha(cat) != ep["catalogue_sha256"]:
        raise ValueError("shared catalogue hash mismatch")
    # Validate exact root ownership against the partition and component columns.
    owner_index = {}
    with cat.open() as f:
        head = f.readline().rstrip("\n")
        if head != "partition\tcomponent\tdiagram_id\tgc\torbit_gc":
            raise ValueError("enriched catalogue header mismatch")
        for line in f:
            z = line.rstrip("\n").split("\t")
            if len(z) != 5:
                raise ValueError("malformed enriched catalogue row")
            key = (z[0], normalize_gc(z[3]))
            owner_index.setdefault(key, set()).add(z[1])
    for entry in byjob.values():
        client = entry["client"]
        for comp, gc in (
            (client["source_component"], client["source_gc"]),
            (client["target_component"], client["target_gc"]),
        ):
            owners = owner_index.get(
                (str(client["partition"]), normalize_gc(gc)), set()
            )
            if owners != {comp}:
                raise ValueError(
                    f"client root lacks unique exact catalogue ownership: expected {comp}, found {sorted(owners)}"
                )
    return {
        "endpoint": ep,
        "clients_sha256": sha(cp),
        "catalogue_sha256": sha(cat),
        "configuration_sha256": config_sha,
        "clients": byjob,
        "catalogue_path": str(cat.resolve()),
        "clients_path": str(cp.resolve()),
    }


def one_job_catalogue_components(cat_path, partition, gc):
    result = set()
    target = normalize_gc(gc)
    with Path(cat_path).open() as f:
        next(f)
        for line in f:
            z = line.rstrip("\n").split("\t")
            if len(z) == 5 and z[0] == str(partition) and normalize_gc(z[3]) == target:
                result.add(z[1])
    return result


def validate_derived_jobs(path, expected_job, partition, catalogue):
    rows = Path(path).read_text().splitlines()
    if len(rows) != 2 or rows[0] != "job_id\tsource_gc\ttarget_gc":
        raise ValueError("shared certificate needs one derived jobs row")
    z = rows[1].split("\t")
    if len(z) != 3 or not z[0].startswith(expected_job + "_shared_"):
        raise ValueError("derived certificate job ID mismatch")
    source_owners = one_job_catalogue_components(catalogue, partition, z[1])
    target_owners = one_job_catalogue_components(catalogue, partition, z[2])
    if (
        len(source_owners) != 1
        or len(target_owners) != 1
        or source_owners == target_owners
    ):
        raise ValueError(
            "derived endpoints lack unique distinct current component ownership"
        )
    return {
        "certificate_job_id": z[0],
        "source_gc": z[1],
        "target_gc": z[2],
        "source_component": next(iter(source_owners)),
        "target_component": next(iter(target_owners)),
        "derived_jobs_path": str(Path(path).resolve()),
        "derived_jobs_sha256": sha(path),
    }


def verify(binary, cert, jobs, jobid):
    return subprocess.run(
        [str(binary), "--verify", str(jobs), jobid, str(cert)],
        capture_output=True,
        text=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", required=True, type=Path)
    p.add_argument("--jobs", required=True, type=Path)
    p.add_argument("--run-dir", required=True, type=Path)
    p.add_argument("--legacy-verifier", type=Path)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--crossings", type=int, default=9)
    p.add_argument("--states", type=int, default=200000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--resume-from", type=Path)
    p.add_argument("--shared-index", type=Path)
    p.add_argument("--shared-client", action="append")
    p.add_argument("--shared-client-prefix")
    p.add_argument("--shared-clients", type=Path)
    p.add_argument("--shared-catalogue", type=Path)
    a = p.parse_args()
    if not 1 <= a.workers <= 8 or not 0 <= a.crossings <= 16 or a.states < 2:
        p.error("require 1–8 workers, 0–16 crossings, and at least two states")
    if not 0 <= a.seed <= 2**64 - 1:
        p.error("seed must fit unsigned 64-bit integer")
    if a.resume and a.resume_from:
        p.error("choose --resume or --resume-from")
    jobs = load_jobs(a.jobs)
    shared_args = (a.shared_index, a.shared_clients, a.shared_catalogue)
    if a.shared_client and a.shared_client_prefix:
        p.error("choose --shared-client IDs or --shared-client-prefix")
    selectors = a.shared_client or (
        [a.shared_client_prefix + n for n in jobs] if a.shared_client_prefix else None
    )
    if any(shared_args) and (not all(shared_args) or not selectors):
        p.error(
            "--shared-index requires --shared-client-prefix or one --shared-client per job, plus --shared-clients and --shared-catalogue"
        )
    if selectors and not a.shared_index:
        p.error("shared client selectors require --shared-index")
    shared = None
    if a.shared_index:
        shared = shared_config(
            a.shared_index,
            a.shared_clients,
            a.shared_catalogue,
            jobs,
            selectors,
            a.seed,
        )
    root = a.run_dir.resolve()
    oldroot = a.resume_from.resolve() if a.resume_from else None
    if a.resume:
        meta = json.loads((root / "progress.json").read_text())
        if a.seed != meta.get("seed", 0):
            raise ValueError("resume seed mismatch")
        if sha(a.binary) != meta["binary_sha256"] or sha(a.jobs) != meta["jobs_sha256"]:
            raise ValueError("resume binary/input mismatch")
        if a.states < meta["state_budget"] or a.crossings < meta["max_crossings"]:
            raise ValueError("cannot lower saved budget/cap")
        for name, expected in meta["pinned_files"].items():
            if sha(root / name) != expected:
                raise ValueError(f"changed pinned file: {name}")
        if bool(shared) != bool(meta.get("shared_lookup")):
            raise ValueError("shared configuration resume mismatch")
        if (
            shared
            and meta["shared_lookup"]["configuration_sha256"]
            != shared["configuration_sha256"]
        ):
            raise ValueError("shared configuration changed on resume")
    elif oldroot:
        if root.exists():
            raise ValueError("resume destination already exists")
        old = json.loads((oldroot / "progress.json").read_text())
        if a.seed != old.get("seed", 0) or sha(a.jobs) != old["jobs_sha256"]:
            raise ValueError("resume-from seed/jobs mismatch")
        if a.states < old["state_budget"] or a.crossings < old["max_crossings"]:
            raise ValueError("resume-from cannot lower budget/cap")
        for name, expected in old.get("pinned_files", {}).items():
            if sha(oldroot / name) != expected:
                raise ValueError(f"old run pinned file changed: {name}")
        # Validate every persisted frontier/certificate before copying any run data.
        for jobname, st in old.get("jobs", {}).items():
            frontier = oldroot / "jobs" / jobname / "frontier.gcs5"
            if st.get("checkpoint_sha256"):
                if not frontier.exists() or sha(frontier) != st["checkpoint_sha256"]:
                    raise ValueError(f"old frontier pin mismatch: {jobname}")
            if st.get("status") == "connected_verified":
                cert = oldroot / st["certificate"]
                if not cert.exists() or sha(cert) != st["certificate_sha256"]:
                    raise ValueError(f"old certificate pin mismatch: {jobname}")
                derived = (
                    oldroot / st["derived_jobs_path"]
                    if st.get("derived_jobs_path")
                    else oldroot / "jobs.tsv"
                )
                if (
                    st.get("derived_jobs_path")
                    and sha(derived) != st["derived_jobs_sha256"]
                ):
                    raise ValueError(f"old derived jobs pin mismatch: {jobname}")
                certid = st.get("certificate_job_id", jobname)
                for verifier in [
                    oldroot / "gauss_connect",
                    oldroot / "legacy_verifier",
                ]:
                    if verifier.exists():
                        chk = verify(verifier, cert, derived, certid)
                        if chk.returncode:
                            raise ValueError(
                                f"old certificate fails {verifier.name}: {jobname}: {chk.stderr}"
                            )
        root.mkdir(parents=True)
        shutil.copytree(oldroot / "jobs", root / "jobs")
        shutil.copy2(a.binary, root / "gauss_connect")
        shutil.copy2(a.jobs, root / "jobs.tsv")
        shutil.copy2(Path(__file__), root / "run_focused_search.py")
        if a.legacy_verifier:
            shutil.copy2(a.legacy_verifier, root / "legacy_verifier")
        elif (oldroot / "legacy_verifier").exists():
            shutil.copy2(oldroot / "legacy_verifier", root / "legacy_verifier")
        meta = old
        meta["resume_from"] = {
            "path": str(oldroot),
            "progress_sha256": sha(oldroot / "progress.json"),
            "binary_sha256": old["binary_sha256"],
            "jobs_sha256": old["jobs_sha256"],
        }
        meta["binary_sha256"] = sha(root / "gauss_connect")
        meta["jobs_sha256"] = sha(root / "jobs.tsv")
        meta["pinned_files"] = {
            "gauss_connect": sha(root / "gauss_connect"),
            "jobs.tsv": sha(root / "jobs.tsv"),
            "run_focused_search.py": sha(root / "run_focused_search.py"),
        }
        if (root / "legacy_verifier").exists():
            meta["pinned_files"]["legacy_verifier"] = sha(root / "legacy_verifier")
        for name, state in meta.get("jobs", {}).items():
            cert = state.get("certificate")
            if state.get("status") == "connected_verified" and cert:
                certpath = root / cert
                check_jobs = (
                    (root / state["derived_jobs_path"])
                    if state.get("derived_jobs_path")
                    else root / "jobs.tsv"
                )
                jid = state.get("certificate_job_id", name)
                checks = []
                for verifier in [root / "gauss_connect", root / "legacy_verifier"]:
                    if verifier.exists():
                        checks.append(verify(verifier, certpath, check_jobs, jid))
                if not checks or any(x.returncode for x in checks):
                    state["status"] = "verification_failed"
                    state["resume_verification_error"] = "; ".join(
                        x.stderr for x in checks if x.returncode
                    )
            elif state.get("status") == "running":
                state["status"] = "resume_pending"
        if shared:
            meta["shared_lookup"] = {
                "configuration_sha256": shared["configuration_sha256"],
                "clients_sha256": shared["clients_sha256"],
                "catalogue_sha256": shared["catalogue_sha256"],
                "client_ids": {k: v["client_id"] for k, v in shared["clients"].items()},
            }
        meta["copied_frontier_sha256"] = {
            name: sha(root / "jobs" / name / "frontier.gcs5")
            for name, st in meta.get("jobs", {}).items()
            if st.get("checkpoint_sha256")
        }
    else:
        root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(a.binary, root / "gauss_connect")
        shutil.copy2(a.jobs, root / "jobs.tsv")
        shutil.copy2(Path(__file__), root / "run_focused_search.py")
        if a.legacy_verifier:
            shutil.copy2(a.legacy_verifier, root / "legacy_verifier")
        meta = {
            "schema": "focused-depth-search-v2",
            "created_utc": now(),
            "binary_sha256": sha(root / "gauss_connect"),
            "jobs_sha256": sha(root / "jobs.tsv"),
            "jobs": {},
            "pinned_files": {
                "gauss_connect": sha(root / "gauss_connect"),
                "jobs.tsv": sha(root / "jobs.tsv"),
                "run_focused_search.py": sha(root / "run_focused_search.py"),
            },
        }
        if a.legacy_verifier:
            meta["pinned_files"]["legacy_verifier"] = sha(root / "legacy_verifier")
        if shared:
            meta["shared_lookup"] = {
                "configuration_sha256": shared["configuration_sha256"],
                "clients_sha256": shared["clients_sha256"],
                "catalogue_sha256": shared["catalogue_sha256"],
                "client_ids": {k: v["client_id"] for k, v in shared["clients"].items()},
            }
    # If copied status had derived manifests, copy and repin files are in the job subtrees. Endpoint tokens never enter run metadata.
    meta.update(
        {
            "status": "running",
            "supervisor_pid": os.getpid(),
            "state_budget": a.states,
            "max_crossings": a.crossings,
            "seed": a.seed,
            "workers": a.workers,
            "time_limit": None,
            "memory_limit": None,
        }
    )
    lock = threading.RLock()

    def persist():
        meta["updated_utc"] = now()
        tmp = root / "progress.tmp"
        tmp.write_text(json.dumps(meta, indent=2) + "\n")
        tmp.replace(root / "progress.json")

    with lock:
        persist()

    def one(item):
        name, source_gc, target_gc = item
        prior = meta["jobs"].get(name, {})

        def verification_inputs(cert):
            if shared:
                derived = cert.with_suffix(".jobs.tsv")
                if derived.exists():
                    details = validate_derived_jobs(
                        derived,
                        name,
                        shared["clients"][name]["client"]["partition"],
                        shared["catalogue_path"],
                    )
                    return derived, details["certificate_job_id"], details
            return root / "jobs.tsv", name, None

        if prior.get("status") == "connected_verified":
            cert = root / prior["certificate"]
            if sha(cert) != prior["certificate_sha256"]:
                raise ValueError("saved certificate changed")
            if prior.get("derived_jobs_path"):
                derived = root / prior["derived_jobs_path"]
                jid = prior["certificate_job_id"]
                if sha(derived) != prior["derived_jobs_sha256"]:
                    raise ValueError("saved derived jobs manifest changed")
            else:
                derived = root / "jobs.tsv"
                jid = name
            checks = []
            for verifier in [root / "gauss_connect", root / "legacy_verifier"]:
                if verifier.exists():
                    result = verify(verifier, cert, derived, jid)
                    checks.append(result)
            if not checks or any(x.returncode for x in checks):
                raise ValueError("saved certificate failed current verifier replay")
            return
        folder = root / "jobs" / name
        folder.mkdir(parents=True, exist_ok=True)
        checkpoint = folder / "frontier.gcs5"
        if (
            checkpoint.exists()
            and prior.get("checkpoint_sha256")
            and sha(checkpoint) != prior["checkpoint_sha256"]
        ):
            raise ValueError("saved checkpoint changed")
        occupied = []
        for f in folder.glob("stage*.*"):
            m = re.fullmatch(r"stage(\d+)\.(?:tsv|log)", f.name)
            if m:
                occupied.append(int(m.group(1)))
        stage = max([len(prior.get("stages", [])) + 1, *[x + 1 for x in occupied]])
        result = folder / f"stage{stage:02d}.tsv"
        log = folder / f"stage{stage:02d}.log"
        command = [
            str(root / "gauss_connect"),
            str(root / "jobs.tsv"),
            name,
            str(a.crossings),
            str(a.states),
            str(checkpoint),
            str(result),
            "--seed",
            str(a.seed),
        ]
        if checkpoint.exists():
            command.append("--resume")
        if shared:
            command.extend(
                [
                    "--shared-index",
                    str(Path(a.shared_index).resolve()),
                    "--shared-client",
                    shared["clients"][name]["client_id"],
                ]
            )
        state = {
            "status": "running",
            "started_utc": now(),
            "argv": command,
            "stages": prior.get("stages", []),
            "source_gc": source_gc,
            "target_gc": target_gc,
        }
        env = dict(os.environ, RAYON_NUM_THREADS="1")
        with log.open("x") as stream:
            process = subprocess.Popen(
                command, stdout=stream, stderr=subprocess.STDOUT, env=env
            )
            with lock:
                state["pid"] = process.pid
                meta["jobs"][name] = state
                persist()
            rc = process.wait()
        fields = (
            result.read_text().splitlines()[0].split("\t") if result.exists() else []
        )
        state.update(
            {
                "pid": None,
                "finished_utc": now(),
                "exit_code": rc,
                "result_fields": fields,
                "status": "error",
            }
        )
        if rc == 0 and fields and fields[0] == "connected":
            try:
                verify_jobs, verify_id, derived_info = verification_inputs(result)
            except Exception as e:
                state.update(
                    {"status": "verification_failed", "verification_error": repr(e)}
                )
                derived_info = None
            if state["status"] != "verification_failed":
                checks = []
                for verifier in ["gauss_connect", "legacy_verifier"]:
                    if not (root / verifier).exists():
                        continue
                    chk = verify(root / verifier, result, verify_jobs, verify_id)
                    checks.append(
                        {
                            "verifier": verifier,
                            "exit_code": chk.returncode,
                            "stdout": chk.stdout,
                            "stderr": chk.stderr,
                        }
                    )
                state.update(
                    {
                        "status": "connected_verified"
                        if checks and all(x["exit_code"] == 0 for x in checks)
                        else "verification_failed",
                        "verification": checks,
                        "certificate": str(result.relative_to(root)),
                        "certificate_sha256": sha(result),
                        "certificate_job_id": verify_id,
                    }
                )
                if derived_info:
                    derived_info["actual_source_gc"] = derived_info.pop("source_gc")
                    derived_info["actual_target_gc"] = derived_info.pop("target_gc")
                    derived_info["actual_source_component"] = derived_info.pop(
                        "source_component"
                    )
                    derived_info["actual_target_component"] = derived_info.pop(
                        "target_component"
                    )
                    state.update(derived_info)
                    state["derived_jobs_path"] = str(
                        Path(derived_info["derived_jobs_path"]).relative_to(root)
                    )
                    state["derived_jobs_sha256"] = derived_info["derived_jobs_sha256"]
        elif rc == 0 and fields and fields[0] in ("state_budget", "cap_exhausted"):
            state["status"] = fields[0]
        if checkpoint.exists():
            state["checkpoint_sha256"] = sha(checkpoint)
        state.setdefault("stages", []).append(
            {
                "stage": stage,
                "status": state["status"],
                "result": str(result.relative_to(root)),
                "result_sha256": sha(result) if result.exists() else None,
            }
        )
        with lock:
            meta["jobs"][name] = state
            persist()
        print(f'{name}: {state["status"]}', flush=True)

    try:
        jobs_list = [(name, *codes) for name, codes in jobs.items()]
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            list(pool.map(one, jobs_list))
        meta["status"] = (
            "completed"
            if all(
                meta["jobs"].get(n, {}).get("status") == "connected_verified"
                for n in jobs
            )
            else "completed_with_pending"
        )
    except Exception as error:
        meta["status"] = "supervisor_error"
        meta["error"] = repr(error)
        raise
    finally:
        with lock:
            meta["supervisor_pid"] = None
            persist()


if __name__ == "__main__":
    main()
