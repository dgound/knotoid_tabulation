#!/usr/bin/env python3
"""Verify the complete earlier (pre-37-overlay) baseline from portable evidence."""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PACKAGE=HERE.parent
SNAP=HERE/'inputs/source_snapshot'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def run_json(label,script,args=()):
    cmd=[sys.executable,'-B',str(script),*map(str,args)]
    proc=subprocess.run(cmd,cwd=PACKAGE,text=True,capture_output=True,env=os.environ.copy())
    if proc.returncode:
        raise SystemExit(f'{label} failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout[-3000:]}')
    try: return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f'{label} did not emit one JSON object: {exc}\n{proc.stdout[-3000:]}')

def pinned_inputs_check():
    baseline=json.loads((PACKAGE/'inputs/baseline_summary_20261201.json').read_text())
    paths={
      'remaining_analysis/columns/oriented_symmetry_columns.json':SNAP/'remaining_analysis/columns/oriented_symmetry_columns.json',
      'invariants/results/planar_validated_per_diagram.jsonl':SNAP/'invariants/results/planar_validated_per_diagram.jsonl',
      'invariants/results/spherical_validated_per_diagram.jsonl':SNAP/'invariants/results/spherical_validated_per_diagram.jsonl',
      'invariants/results/planar_per_diagram.jsonl':SNAP/'invariants/results/planar_per_diagram.jsonl',
      'invariants/results/spherical_per_diagram.jsonl':SNAP/'invariants/results/spherical_per_diagram.jsonl',
      'invariants/results/planar_arrow_per_diagram.jsonl':SNAP/'invariants/results/planar_arrow_per_diagram.jsonl',
      'invariants/results/spherical_arrow_per_diagram.jsonl':SNAP/'invariants/results/spherical_arrow_per_diagram.jsonl',
      'up_to_reversal/search/verified_search_positive_evidence.jsonl':SNAP/'up_to_reversal/search/verified_search_positive_evidence.jsonl',
      'up_to_reversal/closure_checks/reviewed_negatives.jsonl':SNAP/'up_to_reversal/closure_checks/reviewed_negatives.jsonl',
      'up_to_reversal/linear_screen/reviewed_negatives.jsonl':SNAP/'up_to_reversal/linear_screen/reviewed_negatives.jsonl'}
    got={}
    for suffix,path in paths.items():
        expected=next((v for k,v in baseline['inputs'].items() if k.endswith(suffix)),None)
        if expected is None or not path.is_file(): raise SystemExit(f'missing pinned baseline input {suffix}')
        actual=sha(path)
        if actual!=expected: raise SystemExit(f'baseline input hash mismatch {suffix}: {actual} != {expected}')
        got[suffix]=actual
    for name,local in [('planar-through-5.json',HERE/'inputs/planar-through-5.json'),('spherical-through-6.json',HERE/'inputs/spherical-through-6.json')]:
        expected=next((v for k,v in baseline['inputs'].items() if k.endswith(name)),None)
        if expected is None or sha(local)!=expected: raise SystemExit(f'catalogue snapshot pin mismatch: {name}')
        got[name]=sha(local)
    impl=PACKAGE/'inputs/aggregate_up_to_reversal_20261201.py'
    if sha(impl)!=baseline['implementation_sha256']: raise SystemExit('historical aggregator implementation SHA mismatch')
    source_manifest=json.loads((SNAP/'SHA256SUMS.json').read_text())
    pinned={r['path']:r['sha256'] for r in source_manifest['entries']}
    actual={p.relative_to(SNAP).as_posix():sha(p) for p in SNAP.rglob('*') if p.is_file() and p.name!='SHA256SUMS.json' and '__pycache__' not in p.parts}
    if actual.keys()!=pinned.keys(): raise SystemExit('source snapshot file inventory differs from SHA256SUMS.json')
    bad={k:(actual[k],pinned[k]) for k in actual if actual[k]!=pinned[k]}
    if bad: raise SystemExit('source snapshot hash mismatch: '+json.dumps(dict(list(bad.items())[:5])))
    if any(p.suffix=='.pyc' for p in SNAP.rglob('*')): raise SystemExit('runtime bytecode must not be pinned source evidence')
    return {'status':'verified','input_count':len(got),'source_snapshot_file_count':len(actual),'implementation_sha256':sha(impl),'input_sha256':got}

def primitive_key(record):
    bit=record.get('bit')
    if bit is None:
        op=record.get('operation')
        bit=1 if op in ('mirror','mirror_up_to_reversal') else 3 if op in ('rotation','rotation_up_to_reversal') else None
    if bit not in (1,3,5,7): raise SystemExit(f'bad primitive-operation binding {record}')
    return (record['space'],record['id'],int(bit))

def check_primitive_coverage(checks):
    rebuilt=load_rows(HERE/'rebuilt_aggregate/up_to_reversal_per_diagram.jsonl')
    all_yes=set(); all_no=set(); all_unknown=set()
    for row in rebuilt:
        for prop in ('mirror_up_to_reversal','rotation_up_to_reversal'):
            for op in row['operations'][prop]:
                key=(row['space'],row['id'],int(op['bit']))
                {'yes':all_yes,'no':all_no,'unknown':all_unknown}[op['status']].add(key)
    if (len(all_no),len(all_yes),len(all_unknown))!=(4875,253,44):
        raise SystemExit(f'primitive coverage totals differ: no={len(all_no)} yes={len(all_yes)} unknown={len(all_unknown)}')
    # The fresh family verifier outputs must identify the exact reviewed extra-negative set.
    extra_ledgers={}
    for filename in ('homotopy_46.jsonl','dbc_8_reviewed.jsonl','nonabelian_4_reviewed.jsonl','finite_2_reviewed.jsonl'):
        for r in (json.loads(x) for x in (HERE/'extras/data'/filename).read_text().splitlines() if x.strip()):
            k=primitive_key(r)
            if r.get('operation') not in ('rotation','rot','3') or r.get('status')!='obstructed':
                raise SystemExit(f'bad reviewed extra-negative row in {filename}: {k}')
            if k in extra_ledgers: raise SystemExit(f'duplicate extra-negative binding {k}')
            extra_ledgers[k]=filename
    if len(extra_ledgers)!=60 or not set(extra_ledgers)<=all_no: raise SystemExit('extra-negative binding set is not exactly 60 members of primitive NO set')
    extra_report=checks['extra_rotation_no']
    returned=set()
    returned.update({('homotopy',str(x)) for x in extra_report.get('homotopy_ids',[])})
    returned.update({('dbc',str(x['space_id'])) for x in extra_report.get('dbc_height_checks',[])})
    returned.update({('nonabelian','planar:'+str(x['id'])) for x in extra_report.get('nonabelian_checks',[])})
    returned.update({('finite','planar:'+str(x['id'])) for x in extra_report.get('finite_checks',[])})
    expected_family=set()
    for key,family in extra_ledgers.items():
        space,ident,_=key
        expected_family.add((family.split('_')[0],f'{space}:{ident}' if family.startswith('dbc') else f'{space}:{ident}' if family.startswith('homotopy') else f'{ident}'))
    # Derive exact output family labels from the four pinned JSONL ledgers.
    expected_family=set()
    for filename,label in (('homotopy_46.jsonl','homotopy'),('dbc_8_reviewed.jsonl','dbc'),('nonabelian_4_reviewed.jsonl','nonabelian'),('finite_2_reviewed.jsonl','finite')):
        for r in (json.loads(x) for x in (HERE/'extras/data'/filename).read_text().splitlines() if x.strip()):
            text=f"{r['space']}:{r['id']}" if label in ('homotopy','dbc') else f"planar:{r['id']}"
            expected_family.add((label,text))
    if returned!=expected_family: raise SystemExit('fresh extra-negative verifier binding set differs from reviewed ledgers')
    screen_report=checks['screen_no']; special_report=checks['special_no']
    def bindings(report,name):
        rows=report.get('bindings')
        if not isinstance(rows,list): raise SystemExit(f'{name} verifier must return exact `bindings`')
        result=set()
        for r in rows:
            if r.get('status') not in ('no','obstructed','verified'):
                raise SystemExit(f'{name} binding is not a verified NO: {r}')
            result.add(primitive_key(r))
        if len(result)!=len(rows): raise SystemExit(f'{name} verifier returned duplicate bindings')
        return result
    screen=bindings(screen_report,'screen_no')
    special=bindings(special_report,'special_no')
    if len(special)!=4: raise SystemExit(f'expected exactly four special-NO checks, got {len(special)}')
    if len(screen)!=4811: raise SystemExit(f'expected 4,811 screen-based NO checks, got {len(screen)}')
    if screen & set(extra_ledgers) or screen & special or set(extra_ledgers) & special:
        raise SystemExit('NO evidence families overlap; require disjoint exact coverage')
    if screen|set(extra_ledgers)|special!=all_no:
        missing=all_no-(screen|set(extra_ledgers)|special); extra=(screen|set(extra_ledgers)|special)-all_no
        raise SystemExit(f'NO evidence binding coverage mismatch; missing={sorted(missing)[:8]} extra={sorted(extra)[:8]}')
    search={(r['space'],r['id'],int(r['bit'])) for r in (json.loads(x) for x in (HERE/'certificates/search_positive_evidence.jsonl').read_text().splitlines() if x.strip())}
    base_report=checks['positive_basecases']
    base={(r['space'],r['id'],1 if r['operation']=='mirror' else 3) for r in base_report.get('claims',[])}
    exact=set()
    for row in rebuilt:
        for prop in ('mirror_up_to_reversal','rotation_up_to_reversal'):
            for op in row['operations'][prop]:
                if op['status']=='yes' and row['literal_code_equal_by_bit'].get(str(op['bit'])):
                    exact.add((row['space'],row['id'],int(op['bit'])))
    if (len(search),len(base),len(exact))!=(56,14,183):
        raise SystemExit(f'YES evidence-family totals differ: search={len(search)} basecase={len(base)} exact={len(exact)}')
    if search&base or search&exact or base&exact or search|base|exact!=all_yes:
        missing=all_yes-(search|base|exact); extra=(search|base|exact)-all_yes
        raise SystemExit(f'YES evidence family coverage mismatch; missing={sorted(missing)[:8]} extra={sorted(extra)[:8]}')
    return {'status':'verified','primitive_operation_counts':{'no':len(all_no),'yes':len(all_yes),'unknown':len(all_unknown)},
            'NO_evidence_coverage':{'screen_witnesses':len(screen),'reviewed_extra_rotation':len(extra_ledgers),'special_closure_Alexander':len(special)},
            'YES_evidence_coverage':{'exact_transformed_codes':len(exact),'replayed_search_certificates':len(search),'knot_type_basecase_claims':len(base)},
            'all_unknowns_preserved':len(all_unknown)==44}

def load_rows(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--knotoid-binary',type=Path,help='Knoto-ID polynomial_invariant executable for Arrow/Jones checks')
    args=ap.parse_args()
    if args.knotoid_binary:
        os.environ['KNOTOID_POLYNOMIAL_INVARIANT']=str(args.knotoid_binary.resolve())
    native=os.environ.get('KNOTOID_POLYNOMIAL_INVARIANT') or shutil.which('polynomial_invariant')
    if not native or not Path(native).is_file(): raise SystemExit('set KNOTOID_POLYNOMIAL_INVARIANT or pass --knotoid-binary (Knoto-ID polynomial_invariant)')
    os.environ['KNOTOID_POLYNOMIAL_INVARIANT']=str(Path(native).resolve())
    checks={}
    checks['pinned_inputs']=pinned_inputs_check()
    checks['search_certificates']=run_json('positive certificate replay',HERE/'replay_search_certificates.py')
    if checks['search_certificates'].get('status')!='verified' or checks['search_certificates'].get('records')!=56:
        raise SystemExit('positive search certificate replay count/status mismatch')
    checks['extra_rotation_no']=run_json('extra rotation obstruction replay',HERE/'extras/verify_extras.py')
    if checks['extra_rotation_no'].get('status') not in ('passed','verified') or checks['extra_rotation_no'].get('rows')!=60:
        raise SystemExit('extra rotation obstruction verification did not pass 60 cases')
    checks['positive_basecases']=run_json('positive classical basecases',HERE/'positive_basecases/verify.py')
    if checks['positive_basecases'].get('status')!='verified' or checks['positive_basecases'].get('diagrams')!=11 or checks['positive_basecases'].get('positive_operation_claims')!=14:
        raise SystemExit('positive basecase check failed its inventory')
    screens=HERE/'screen_no/verify.py'
    if not screens.is_file(): raise SystemExit('baseline/screen_no/verify.py has not been staged yet')
    checks['screen_no']=run_json('screen obstruction witnesses',screens)
    if checks['screen_no'].get('status') not in ('passed','verified'): raise SystemExit('screen obstruction checks failed')
    special=HERE/'special_no/verify.py'
    if not special.is_file(): raise SystemExit('baseline/special_no/verify.py has not been staged yet')
    checks['special_no']=run_json('special closure/Alexander obstructions',special)
    if checks['special_no'].get('status') not in ('passed','verified'): raise SystemExit('special obstruction checks failed')
    oriented=subprocess.run([sys.executable,'-B',str(HERE/'rebuild_oriented_columns.py')],cwd=PACKAGE,text=True,capture_output=True,check=True,env=os.environ.copy())
    checks['oriented_columns']=json.loads((HERE/'oriented_rebuild_verification.json').read_text())
    if checks['oriented_columns'].get('status')!='verified' or checks['oriented_columns'].get('rows')!=1293: raise SystemExit('oriented column reconstruction failed')
    aggregate=subprocess.run([sys.executable,'-B',str(HERE/'rebuild_preoverlay_aggregate.py')],cwd=PACKAGE,text=True,capture_output=True,check=True,env=os.environ.copy())
    checks['preoverlay_aggregate']=json.loads((HERE/'preoverlay_rebuild_verification.json').read_text())
    if checks['preoverlay_aggregate'].get('status')!='verified' or checks['preoverlay_aggregate'].get('records')!=1293 or checks['preoverlay_aggregate'].get('unknown_property_count')!=37: raise SystemExit('pre-overlay baseline does not match pinned snapshot')
    checks['primitive_evidence_coverage']=check_primitive_coverage(checks)
    report={'schema':'up-to-reversal-earlier-baseline-verification-v1','status':'verified',
            'scope':'Rebuilds the earlier 1,293-record aggregate from pinned invariant snapshots, 60 reviewed rotation obstructions, 56 replayed positives, 11 theorem-backed knot-type basecases, and the reviewed special NO evidence. It does not freshly recompute every original invariant profile or repeat identity searches.',
            'checks':checks}
    output=HERE/'verification.json'; output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'status':report['status'],'baseline_records':checks['preoverlay_aggregate']['records'],
                      'pre_overlay_unknown_properties':checks['preoverlay_aggregate']['unknown_property_count'],
                      'search_certificates':checks['search_certificates']['records'],
                      'extra_rotation_NO':checks['extra_rotation_no']['rows'],
                      'positive_basecases':checks['positive_basecases']['positive_operation_claims'],
                      'report':str(output)},indent=2))
if __name__=='__main__':main()
