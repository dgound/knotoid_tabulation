#!/usr/bin/env python3
"""Bounded p=11,13 two-parameter Alexander-shadow extension.

Uses the reviewed projection/canonicalization implementation without editing
its files. Scope is pinned to the current 74 unresolved proper properties.
"""
from __future__ import annotations
import collections, hashlib, importlib, json, sys, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]
INV=WORK/'invariants'
sys.path.insert(0,str(INV))
import recompute_alexander_two_parameter as core

DATA=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data')
PLAN=DATA/'planar-through-5.json'; SPHERE=DATA/'spherical-through-6.json'
JOBS=WORK/'search/runs/tier2_identity_200k_cap_n_plus4_20261201/eligible_jobs.jsonl'
VALIDATED=INV/'results/validated_screen_summary.json'
LOWER=INV/'results/alexander_two_parameter'
PARAMS=[(p,s,t) for p in (11,13) for s in range(1,p) for t in range(1,p)]

def sha(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def code_text(word,signs,exterior):
    return f"{' '.join(map(str,word))}|{signs}|{' '.join(map(str,exterior))}"

def main():
    out=HERE/'results';out.mkdir(parents=True,exist_ok=True)
    jobs=[json.loads(x) for x in JOBS.read_text().splitlines() if x.strip()]
    if len(jobs)!=74 or len({(j['space'],j['id'],j['operation']) for j in jobs})!=74:
        raise SystemExit('expected 74 unique eligible properties')
    if sum(bool(j.get('knot_type')) for j in jobs):raise SystemExit('eligible properties unexpectedly include knot-type rows')
    if any(j.get('status')!='unknown' or j.get('theory_obstructed') for j in jobs):
        raise SystemExit('eligible property list contains noncandidate or pre-obstructed job')
    byspace={}
    for space,path,spherical in [('planar',PLAN,False),('spherical',SPHERE,True)]:
        records=json.loads(path.read_text())['records'];byspace[space]={r['id']:r for r in records}
    core.ALL_PARAMS=PARAMS
    rows=[]; started=time.monotonic()
    for i,job in enumerate(jobs,1):
        rec=byspace[job['space']][job['id']]
        g=rec['gauss']; n=int(rec['crossings']); spherical=job['space']=='spherical'
        raw=code_text(g['visits'],g['signs'],g['exterior'])
        if raw!=job['source_code']:raise SystemExit(f"source code mismatch for {job['job_id']}")
        bit=int(job['operation_mask'])
        tw,ts,te=core.sym.transform(g['visits'],g['signs'],g['exterior'],n,bit)
        if code_text(tw,ts,te)!=job['target_code']:raise SystemExit(f"target code mismatch for {job['job_id']}")
        row=core.run_record(rec,spherical,[bit])
        row.update({'eligible_job_id':job['job_id'],'space':job['space'],'operation':job['operation'],
                    'operation_mask':bit,'source_knot_type_flag':job.get('knot_type'),
                    'source_code':raw,'target_code':job['target_code']})
        rows.append(row)
        if i%10==0 or i==len(jobs):print(f'computed {i}/{len(jobs)} properties in {time.monotonic()-started:.1f}s',flush=True)

    # Reuse the reviewed list of actual planar R1 and spherical R1/R2/R3 pairs.
    move=core.move_checks()
    if not move['all_match']:raise SystemExit('actual move profile check failed')
    result_path=out/'per_property.jsonl'
    with result_path.open('w') as f:
        for row in rows:f.write(json.dumps(row,separators=(',',':'))+'\n')

    counts=collections.Counter(); crossing_counts=collections.defaultdict(collections.Counter)
    new=[]; lower_seen=[]
    lower_paths={s:LOWER/f'{s}_per_diagram.jsonl' for s in ('planar','spherical')}
    lower={s:{r['id']:r for r in map(json.loads,p.read_text().splitlines())} for s,p in lower_paths.items() if p.exists()}
    for row in rows:
        bit=str(row['operation_mask']); space=row['space']; ident=row['id']; n=str(row['crossings'])
        for param,tests in row['parameters'].items():
            test=tests[int(bit)]; status=test['status']; p=int(param.split('_')[0][1:])
            counts[(p,bit,status)]+=1;crossing_counts[(p,bit,n)][status]+=1
            if status=='obstructed':
                prior=lower.get(space,{}).get(ident)
                prior_tested=prior and bit in prior.get('tested_operations',[])
                prior_obstructed=bool(prior_tested and any(v.get(bit,{}).get('status')=='obstructed' for v in prior['parameters'].values()))
                if not prior_obstructed:
                    new.append({'space':space,'id':ident,'crossings':int(n),'operation':row['operation'],'operation_mask':int(bit),'parameter':param,'witness':test['witness'],'prior_lower_screen_tested_same_operation':bool(prior_tested),'prior_p3_p5_p7_obstruction':prior_obstructed})
        prior=lower.get(space,{}).get(ident)
        if prior and bit in prior.get('tested_operations',[]):lower_seen.append({'space':space,'id':ident,'operation_mask':bit})

    pinned_paths=[JOBS,VALIDATED,PLAN,SPHERE]
    pinned_paths += [Path(core.__file__),Path(core.lin.__file__),Path(core.w1.__file__),Path(core.sym.__file__),Path(core.lin.audit.__file__),core.w1.MOVE_AUDIT]
    for path in lower_paths.values():
        if path.exists():pinned_paths.append(path)
    pins={str(p):sha(p) for p in sorted(set(pinned_paths))}
    summary={
      'schema':'two-parameter-alexander-shadow-extended-primes-v1',
      'scope':{'eligible_properties':74,'population_description':'remaining symmetry-property cases after excluding known classical/normal representatives','by_space':dict(collections.Counter(j['space'] for j in jobs)),'by_operation':dict(collections.Counter(j['operation'] for j in jobs)),'raw_source_knot_type_flag_counts':{str(k):v for k,v in collections.Counter(j.get('knot_type') for j in jobs).items()},'knot_type_flag_note':'The catalogue flag is preserved row-by-row; planar knotType=false is not interpreted as spherical non-knot-type/properness.','candidate_manifest':str(JOBS),'candidate_manifest_sha256':sha(JOBS),'selection_basis':'current tier2 eligible_jobs after validated invariant screens; source row and transformed target revalidated against exact catalogue diagrams'},
      'family':{'fields':[11,13],'s_and_t':'all nonzero field elements','parameters_per_field':{'11':100,'13':144},'positive_under':'t*a + (1-t/s)*b','positive_over':'s^-1*b','negative_under':'t^-1*a + (1-s/t)*b','negative_over':'s*b','region_rule':'region-left = t*region-right + arc-color','profile_projection':'existing canonical projected affine-subspace profile; planar outer/tail/head coordinates, spherical tail/head plus endpoint arcs'},
      'method':'Reused recompute_alexander_two_parameter.run_record, the same diagram transforms, finite-field equations, affine solver, projected-kernel RREF, and fiber multiplicity. Screened only each eligible source and its specified target across the eight-transform orbit; no full coloring tuple enumeration and no equality-based classification.',
      'cross_checks':{'parameter_count':len(PARAMS),'move_checks':{'case_count':move['case_count'],'all_match':move['all_match'],'fixture_path':move['sphere_move_fixture_path'],'fixture_sha256':move['sphere_move_fixture_sha256']},'t_minus_one_comparison':'run_record asserts the new general profile equals the existing t=-1 one-parameter profile at each p,s,transform; no assertion failures.'},
      'outputs':{'per_property':str(result_path.resolve()),'per_property_sha256':sha(result_path)},
      'counts_by_prime_operation':{str(p):{bit:{st:counts[(p,bit,st)] for st in ('obstructed','unknown') if counts[(p,bit,st)]} for bit in sorted({b for pp,b,st in counts if pp==p})} for p in (11,13)},
      'crossing_counts':{f'p{p}_{bit}_n{n}':dict(v) for (p,bit,n),v in sorted(crossing_counts.items())},
      'new_obstructions_vs_prior_p3_p5_p7_output':new,
      'prior_lower_field_coverage':{'eligible_properties_with_same_operation_in_old_output':len(lower_seen),'note':'The old two-parameter run is not the selection source; this field only distinguishes genuinely new p=11/13 obstructions where the same property/operation was previously tested.'},
      'source_sha256':pins,'runner_sha256':sha(Path(__file__).resolve()),
      'interpretation':'A mismatch is a necessary-invariant obstruction for that operation, conditional on the reviewed shadow-biquandle invariance. Equal profiles remain UNKNOWN and establish no equivalence.'
    }
    summary_path=out/'summary.json';summary_path.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({'summary':str(summary_path.resolve()),'summary_sha256':sha(summary_path),'per_property_sha256':sha(result_path),'elapsed_seconds':round(time.monotonic()-started,2),'move_cases':move['case_count'],'new_obstruction_count':len(new),'by_prime_operation':summary['counts_by_prime_operation']},indent=2))
if __name__=='__main__':main()
