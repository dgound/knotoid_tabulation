#!/usr/bin/env python3
"""Recompute the five-cycle-type aggregation and grouped inequalities."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
B=HERE.parent.parent
PROFILES=HERE/'verification'/'s5'/'results'
def parse(path):
    out={}
    for line in path.read_text().splitlines():
        if line.startswith('P\t'):
            q=line.split('\t')
            out[tuple(q[1:8])]=int(q[8])
    return out
profiles={p.stem.removesuffix('_S5'):parse(p) for p in PROFILES.glob('*_S5.tsv')}
assert len(profiles)==36, len(profiles)
ids={c['id'] for c in json.loads((HERE/'verification'/'cases36.json').read_text())['cases']}
assert set(profiles)==ids
transpose=lambda k:(k[0],k[4],k[3],k[2],k[1])
# Compute source and reverse counts for every prescribed five-type tuple.
agg={}
for case,d in profiles.items():
    source={}; reverse={}
    for key,n in d.items():
        p=key[:5]; q=transpose(p)
        source[p]=source.get(p,0)+n
        reverse[q]=reverse.get(q,0)+n
    agg[case]=(source,reverse)
# 4_80 worked condition from user-specified exact five-cycle-type tuple.
P=('2,2,1','2,1,1,1','3,1,1','4,1','2,2,1')
assert (agg['4_80'][0].get(P,0),agg['4_80'][1].get(P,0))==(240,360)
G=json.loads((HERE/'grouping.json').read_text())
covered=set()
for condition in G['selected_conditions']:
    indices=tuple(int(i) for i in condition['condition'])
    values=tuple(condition['condition'][str(i)] for i in indices)
    row_separated=set()
    for case,(s,r) in agg.items():
        def sum_matching(d):
            return sum(n for p,n in d.items() if all(p[i]==v for i,v in zip(indices,values)))
        pair=(sum_matching(s),sum_matching(r))
        saved=G['cases'][case][condition['condition_id']]
        assert pair==(saved['source_count'],saved['reverse_count']), (case,condition['condition_id'],pair,saved)
        if pair[0]!=pair[1]: row_separated.add(case)
    assert row_separated==set(condition['separated_case_ids'])
    covered |= row_separated
assert covered==set(profiles), sorted(set(profiles)-covered)
print(f'OK: {len(profiles)} cases; all covered; 4_80 witness {agg["4_80"][0][P]}/{agg["4_80"][1][P]}.')
