#!/usr/bin/env python3
"""Verify hashes for the portable reference bundle."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
B=HERE/'verification'
manifest=json.loads((B/'bundle_manifest.json').read_text())
for rel,digest in manifest['files'].items():
    got=hashlib.sha256((B/rel).read_bytes()).hexdigest()
    assert got==digest,(rel,got,digest)
assert len(manifest['case_ids'])==36
print(f"OK: {len(manifest['files'])} bundle files, {manifest['case_count']} cases.")
