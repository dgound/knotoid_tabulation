#!/usr/bin/env python3
"""Recompute all bundled S5 profiles with per-case 60-second timeouts."""
from pathlib import Path
import subprocess,json,sys
HERE=Path(__file__).resolve().parent
V=HERE/'verification'
BIN=V/'s5'/'symmetric_group_profile'
INPUT=V/'s5'/'inputs'
REF=V/'s5'/'results'
OUT=V/'recomputed_s5'
CAP='12096000'
SECONDS='60'

def parse(path):
    meta={};profile={}
    for line in path.read_text().splitlines():
        q=line.split('\t')
        if q[0]=='P':profile[tuple(q[1:8])]=int(q[8])
        elif len(q)>1:meta[q[0]]=q[1]
    return meta,profile

def main():
    if not BIN.is_file():raise SystemExit(f'compile the helper first: {BIN}')
    ids=[c['id'] for c in json.loads((V/'cases36.json').read_text())['cases']]
    OUT.mkdir(exist_ok=True)
    for i,ident in enumerate(ids,1):
        inp=INPUT/f'{ident}.txt';out=OUT/f'{ident}_S5.tsv'
        cmd=[str(BIN),'5',str(inp),str(out),SECONDS,CAP]
        try:p=subprocess.run(cmd,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired:raise SystemExit(f'{ident}: process timeout at 60 seconds')
        if p.returncode!=0:raise SystemExit(f'{ident}: helper returned {p.returncode}: {p.stderr or p.stdout}')
        meta,prof=parse(out);refmeta,refprof=parse(REF/f'{ident}_S5.tsv')
        if meta.get('status')!='complete' or meta.get('assignments_examined')!=CAP:
            raise SystemExit(f'{ident}: profile is incomplete ({meta})')
        if prof!=refprof:
            raise SystemExit(f'{ident}: recomputed profile differs from pinned TSV')
        print(f'[{i}/36] {ident}: complete; weighted count {meta["weighted_homomorphism_count"]}',flush=True)
    print(f'OK: recomputed and matched all {len(ids)} S5 profiles.')

if __name__=='__main__':main()
