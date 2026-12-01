#!/usr/bin/env python3
"""Run independent, replay-checked focused jobs without time or RSS cutoffs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--jobs', required=True, type=Path)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--legacy-verifier', type=Path)
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--crossings', type=int, default=9)
    parser.add_argument('--states', type=int, default=200000)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.workers <= 8 or not 0 <= args.crossings <= 14 or args.states < 2:
        parser.error('require 1–8 workers, 0–14 crossings, and at least two states')
    if not 0 <= args.seed <= 2**64-1: parser.error('seed must fit an unsigned 64-bit integer')
    root = args.run_dir.resolve()
    if args.resume:
        meta = json.loads((root/'progress.json').read_text())
        if args.seed != meta.get('seed',0): raise ValueError('resume seed mismatch')
        if sha(args.binary) != meta['binary_sha256'] or sha(args.jobs) != meta['jobs_sha256']:
            raise ValueError('resume binary/input mismatch')
        if args.states < meta['state_budget'] or args.crossings < meta['max_crossings']:
            raise ValueError('cannot lower saved state budget or crossing cap')
        for name, expected in meta['pinned_files'].items():
            if sha(root/name) != expected:
                raise ValueError(f'changed pinned file: {name}')
    else:
        root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(args.binary, root/'gauss_connect')
        shutil.copy2(args.jobs, root/'jobs.tsv')
        if args.legacy_verifier:
            shutil.copy2(args.legacy_verifier, root/'legacy_verifier')
        shutil.copy2(Path(__file__), root/'run_focused_search.py')
        pinned = ['gauss_connect', 'jobs.tsv', 'run_focused_search.py']
        if args.legacy_verifier:
            pinned.append('legacy_verifier')
        meta = {'schema': 'focused-depth-search-v1', 'created_utc': now(),
                'binary_sha256': sha(root/'gauss_connect'),
                'jobs_sha256': sha(root/'jobs.tsv'), 'jobs': {},
                'pinned_files': {name: sha(root/name) for name in pinned}}
    rows = (root/'jobs.tsv').read_text().splitlines()
    if rows[0] != 'job_id\tsource_gc\ttarget_gc':
        raise ValueError('invalid manifest header')
    jobs = [row.split('\t') for row in rows[1:]]
    if any(len(j) != 3 or not re.fullmatch(r'[A-Za-z0-9_-]+', j[0]) for j in jobs):
        raise ValueError('invalid manifest row')
    if len({j[0] for j in jobs}) != len(jobs):
        raise ValueError('duplicate job ID')
    meta.update({'status': 'running', 'supervisor_pid': os.getpid(),
                 'state_budget': args.states, 'max_crossings': args.crossings, 'seed': args.seed,
                 'workers': args.workers, 'time_limit': None, 'memory_limit': None})
    lock = threading.Lock()

    def persist():
        meta['updated_utc'] = now()
        temp = root/'progress.tmp'
        temp.write_text(json.dumps(meta, indent=2)+'\n')
        temp.replace(root/'progress.json')

    with lock:
        persist()

    def one(job):
        name = job[0]
        prior = meta['jobs'].get(name, {})
        if prior.get('status') == 'connected_verified':
            cert = root/prior['certificate']
            if sha(cert) != prior['certificate_sha256']:
                raise ValueError('saved certificate changed')
            subprocess.run([str(root/'gauss_connect'), '--verify', str(root/'jobs.tsv'),
                            name, str(cert)], check=True, capture_output=True)
            return
        folder = root/'jobs'/name
        folder.mkdir(parents=True, exist_ok=True)
        checkpoint = folder/'frontier.gcs5'
        if checkpoint.exists() and prior.get('checkpoint_sha256'):
            if sha(checkpoint) != prior['checkpoint_sha256']:
                raise ValueError('saved checkpoint changed')
        stage = len(prior.get('stages', []))+1
        result = folder/f'stage{stage:02d}.tsv'
        log = folder/f'stage{stage:02d}.log'
        command = [str(root/'gauss_connect'), str(root/'jobs.tsv'), name,
                   str(args.crossings), str(args.states), str(checkpoint), str(result), '--seed', str(args.seed)]
        if checkpoint.exists():
            command.append('--resume')
        state = {'status': 'running', 'started_utc': now(), 'argv': command,
                 'stages': prior.get('stages', []), 'source_gc': job[1], 'target_gc': job[2]}
        env = dict(os.environ, RAYON_NUM_THREADS='1')
        with log.open('x') as stream:
            process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT, env=env)
            with lock:
                state['pid'] = process.pid; meta['jobs'][name] = state; persist()
            rc = process.wait()
        fields = result.read_text().splitlines()[0].split('\t') if result.exists() else []
        state.update({'pid': None, 'finished_utc': now(), 'exit_code': rc,
                      'result_fields': fields, 'status': 'error'})
        if rc == 0 and fields and fields[0] == 'connected':
            verification = []
            for verifier in ['gauss_connect', 'legacy_verifier']:
                if not (root/verifier).exists():
                    continue
                check = subprocess.run([str(root/verifier), '--verify', str(root/'jobs.tsv'),
                                        name, str(result)], capture_output=True, text=True)
                verification.append({'verifier': verifier, 'exit_code': check.returncode,
                                     'stdout': check.stdout, 'stderr': check.stderr})
            state.update({'status': 'connected_verified' if all(v['exit_code'] == 0 for v in verification)
                          else 'verification_failed', 'verification': verification,
                          'certificate': str(result.relative_to(root)),
                          'certificate_sha256': sha(result)})
        elif rc == 0 and fields and fields[0] in ['state_budget', 'cap_exhausted']:
            state['status'] = fields[0]
        if checkpoint.exists():
            state['checkpoint_sha256'] = sha(checkpoint)
        state['stages'].append({'stage': stage, 'status': state['status'],
                                'result': str(result.relative_to(root)),
                                'result_sha256': sha(result) if result.exists() else None})
        with lock:
            meta['jobs'][name] = state; persist()
        print(f'{name}: {state["status"]}', flush=True)

    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(one, jobs))
        meta['status'] = 'completed' if all(j['status'] == 'connected_verified' for j in meta['jobs'].values()) else 'completed_with_pending'
    except Exception as error:
        meta['status'] = 'supervisor_error'; meta['error'] = repr(error)
        raise
    finally:
        with lock:
            meta['supervisor_pid'] = None; persist()


if __name__ == '__main__':
    main()
