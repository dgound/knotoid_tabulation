#!/usr/bin/env python3
"""Rebuild and compare the pinned baseline before the 37 later overlays."""
from __future__ import annotations
import hashlib, importlib.util, json, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PACKAGE=HERE.parent
SNAP=HERE/'inputs/source_snapshot'
RUNTIME=HERE/'runtime_inputs'; OUT=HERE/'rebuilt_aggregate'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def canonical_sha(value): return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load_jsonl(p): return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def write_jsonl(p,rows): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows))
def rebase_linear():
    source=SNAP/'up_to_reversal/linear_screen/reviewed_negatives.jsonl'
    rows=load_jsonl(source)
    for r in rows:
        ev=r['evidence']
        check=SNAP/'up_to_reversal/linear_screen/root_independent_witness_check.json'
        ev['independent_review']['check_path']=str(check.resolve())
        src=ev.get('sources',{})
        pathmap={
          'full_screen_results_path':SNAP/'up_to_reversal/linear_screen/results.jsonl',
          'full_screen_summary_path':SNAP/'up_to_reversal/linear_screen/summary.json',
          'screen_wrapper_path':SNAP/'up_to_reversal/linear_screen/run_full_boundary_screen.py',
          'two_parameter_family_path':SNAP/'invariants/recompute_alexander_two_parameter.py',
          'planar_catalogue_path':HERE/'inputs/planar-through-5.json',
        }
        for key,path in pathmap.items():
            if key in src: src[key]=str(path.resolve())
        r['evidence_sha256']=canonical_sha(ev)
    dest=RUNTIME/'linear_screen/reviewed_negatives.jsonl'; write_jsonl(dest,rows); return dest

def rebase_closure():
    source=SNAP/'up_to_reversal/closure_checks/reviewed_negatives.jsonl'
    rows=load_jsonl(source)
    for r in rows:
        ev=r['evidence']
        note=SNAP/'up_to_reversal/closure_checks/rotation_closure_proof.md'
        if ev.get('proof_note',{}).get('sha256'):
            ev['proof_note']['path']=str(note.resolve())
        r['evidence_sha256']=canonical_sha(ev)
    dest=RUNTIME/'closure_checks/reviewed_negatives.jsonl'; write_jsonl(dest,rows); return dest

def main():
    RUNTIME.mkdir(parents=True,exist_ok=True); OUT.mkdir(parents=True,exist_ok=True)
    modpath=PACKAGE/'inputs/aggregate_up_to_reversal_20261201.py'
    spec=importlib.util.spec_from_file_location('historical_aggregate',modpath); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    mod.OUT=OUT
    mod.CATALOGUES={'planar':HERE/'inputs/planar-through-5.json','spherical':HERE/'inputs/spherical-through-6.json'}
    mod.ORIENTED=HERE/'rebuilt_oriented_columns/oriented_symmetry_columns.json'
    mod.SCREEN_FILES={
      'planar_validated':SNAP/'invariants/results/planar_validated_per_diagram.jsonl',
      'spherical_validated':SNAP/'invariants/results/spherical_validated_per_diagram.jsonl',
      'planar_affine':SNAP/'invariants/results/planar_per_diagram.jsonl',
      'spherical_affine':SNAP/'invariants/results/spherical_per_diagram.jsonl',
      'planar_arrow':SNAP/'invariants/results/planar_arrow_per_diagram.jsonl',
      'spherical_arrow':SNAP/'invariants/results/spherical_arrow_per_diagram.jsonl'}
    mod.SEARCH_POSITIVES=HERE/'certificates/search_positive_evidence.jsonl'
    mod.REVIEWED_CLOSURE_NEGATIVES=rebase_closure()
    mod.REVIEWED_LINEAR_NEGATIVES=rebase_linear()
    mod.main()
    rebuilt=load_jsonl(OUT/'up_to_reversal_per_diagram.jsonl')
    pinned=load_jsonl(PACKAGE/'inputs/up_to_reversal_per_diagram.jsonl')
    key=lambda r:(r['space'],r['id'])
    rb={key(r):r for r in rebuilt}; old={key(r):r for r in pinned}
    if len(rb)!=1293 or rb.keys()!=old.keys(): raise SystemExit(f'aggregate row inventory mismatch {len(rb)} vs {len(old)}')
    diffs=[]
    for k,r in rb.items():
        q=old[k]
        fields=('crossings','mirror_up_to_reversal','rotation_up_to_reversal')
        if tuple(r.get(x) for x in fields)!=tuple(q.get(x) for x in fields):
            diffs.append({'key':k,'rebuilt':tuple(r.get(x) for x in fields),'pinned':tuple(q.get(x) for x in fields)})
        for prop in ('mirror_up_to_reversal','rotation_up_to_reversal'):
            old_by={int(x['bit']):x for x in q['operations'][prop]}
            new_by={int(x['bit']):x for x in r['operations'][prop]}
            if old_by.keys()!=new_by.keys():
                diffs.append({'key':k,'property':prop,'reason':'primitive bit inventory mismatch'}); continue
            for bit in old_by:
                a,b=old_by[bit],new_by[bit]
                if a['status']!=b['status'] or a['target_code']!=b['target_code']:
                    diffs.append({'key':k,'property':prop,'bit':bit,'old_status':a['status'],'new_status':b['status'],
                                  'old_target':a['target_code'],'new_target':b['target_code']})
    if diffs: raise SystemExit('rebuilt baseline statuses/targets differ: '+json.dumps(diffs[:10]))
    unknown=[]
    for r in rebuilt:
        if 'unknown' in (r['mirror_up_to_reversal'],r['rotation_up_to_reversal']): unknown.append([r['space'],r['id']])
    if len(unknown)!=37: raise SystemExit(f'expected 37 pre-overlay unknown properties, found {len(unknown)}')
    counts={sp:{pr:{st:sum(r['space']==sp and r[pr]==st for r in rebuilt) for st in ('yes','no','unknown')}
                for pr in ('mirror_up_to_reversal','rotation_up_to_reversal')} for sp in ('planar','spherical')}
    primitive={str(bit):{state:sum(op['status']==state for row in rebuilt for prop in ('mirror_up_to_reversal','rotation_up_to_reversal') for op in row['operations'][prop] if op['bit']==bit) for state in ('yes','no','unknown')} for bit in (1,3,5,7)}
    report={'schema':'portable-preoverlay-baseline-rebuild-v1','status':'verified','records':len(rebuilt),
            'statuses_and_primitive_targets_equal_to_pinned_historical_baseline':True,'unknown_property_count':len(unknown),'primitive_operation_counts':primitive,
            'unknown_properties':unknown,'counts_by_space':counts,
            'rebuild_sources':{'oriented_columns':sha(HERE/'rebuilt_oriented_columns/oriented_symmetry_columns.json'),
               'historical_aggregator_source':sha(modpath),'positive_search_manifest':sha(HERE/'certificates/search_positive_evidence.jsonl'),
               'closure_reviews':sha(mod.REVIEWED_CLOSURE_NEGATIVES),'linear_reviews':sha(mod.REVIEWED_LINEAR_NEGATIVES)},
            'result_sha256':sha(OUT/'up_to_reversal_per_diagram.jsonl')}
    (HERE/'preoverlay_rebuild_verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('status','records','unknown_property_count','counts_by_space','result_sha256')},indent=2))
if __name__=='__main__': main()
