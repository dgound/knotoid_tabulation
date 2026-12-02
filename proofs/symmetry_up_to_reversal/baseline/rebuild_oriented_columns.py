#!/usr/bin/env python3
"""Rebuild pre-overlay oriented columns from pinned screens, reviewed negatives and positives."""
from __future__ import annotations
import hashlib, json, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PACKAGE=HERE.parent
SNAP=HERE/'inputs/source_snapshot'
OUT=HERE/'rebuilt_oriented_columns'
EXTRA=HERE/'extras/data'
NEGATIVE_FILES=[EXTRA/n for n in ('homotopy_46.jsonl','dbc_8_reviewed.jsonl','nonabelian_4_reviewed.jsonl','finite_2_reviewed.jsonl')]

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def rows(path): return json.loads(path.read_text())['rows']
def main():
    if len(NEGATIVE_FILES)!=4 or any(not p.is_file() for p in NEGATIVE_FILES):
        raise SystemExit('required four reviewed extra-negative ledgers are not present')
    OUT.mkdir(parents=True,exist_ok=True)
    script=SNAP/'recompute_columns.py'
    cmd=[sys.executable,'-B',str(script),'--out',str(OUT)]
    for path in NEGATIVE_FILES: cmd.extend(['--negative-jsonl',str(path)])
    subprocess.run(cmd,cwd=SNAP,check=True)
    rebuilt=rows(OUT/'oriented_symmetry_columns.json')
    pinned=rows(SNAP/'remaining_analysis/columns/oriented_symmetry_columns.json')
    key=lambda r:(r['space'],r['id'])
    rb={key(r):r for r in rebuilt}; pin={key(r):r for r in pinned}
    if len(rb)!=1293 or rb.keys()!=pin.keys(): raise SystemExit(f'row inventory mismatch: rebuilt={len(rb)} pinned={len(pin)}')
    diffs=[]
    for k,r in rb.items():
        old=pin[k]
        if (r['crossings'],r['mirror'],r['rotation'])!=(old['crossings'],old['mirror'],old['rotation']):
            diffs.append({'key':k,'rebuilt':(r['crossings'],r['mirror'],r['rotation']),'pinned':(old['crossings'],old['mirror'],old['rotation'])})
    if diffs: raise SystemExit('rebuilt oriented columns disagree with pinned baseline: '+json.dumps(diffs[:8]))
    summary={'schema':'portable-oriented-column-rebuild-v1','status':'verified','rows':len(rebuilt),
             'status_comparison':'All 1,293 (space,id,crossings,mirror,rotation) values equal the historical pinned oriented baseline.',
             'pinned_baseline_sha256':sha(SNAP/'remaining_analysis/columns/oriented_symmetry_columns.json'),
             'rebuilt_sha256':sha(OUT/'oriented_symmetry_columns.json'),
             'reviewed_extra_ledgers':{p.name:sha(p) for p in NEGATIVE_FILES},
             'counts':{col:{state:sum(r[col]==state for r in rebuilt) for state in ('yes','no','unknown')} for col in ('mirror','rotation')}}
    (HERE/'oriented_rebuild_verification.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
if __name__=='__main__': main()
