#!/usr/bin/env python3
"""Replay the portable focused-search certificates; never change class labels."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, default=root/'verification/focused_connections')
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    manifest = json.loads((bundle/'manifest.json').read_text())
    jobs = bundle/'jobs.tsv'
    if sha(jobs) != manifest['jobs_sha256']:
        raise ValueError('job manifest hash mismatch')
    ids = [entry['job_id'] for entry in manifest['certificates']]
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate certificate job')
    for entry in manifest['certificates']:
        certificate = bundle/entry['certificate']
        if sha(certificate) != entry['sha256']:
            raise ValueError(f'certificate hash mismatch: {entry["job_id"]}')
        subprocess.run([str(args.binary.resolve()), '--verify', str(jobs),
                        entry['job_id'], str(certificate)], check=True)
    print(f'All {len(ids)} certificates replayed successfully.')


if __name__ == '__main__':
    main()
