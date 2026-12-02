#!/usr/bin/env python3
"""Exhaustively verify one p=11 Alexander-profile mismatch by full colors."""
from __future__ import annotations
import collections, hashlib, json, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]
INV=WORK/'invariants'
sys.path.insert(0,str(INV))
import recompute_alexander_two_parameter as core

DATA=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json')
JOBS=WORK/'search/runs/tier2_identity_200k_cap_n_plus4_20261201/eligible_jobs.jsonl'
RUN_SUMMARY=HERE/'results/summary.json'
P,S,T,BIT=11,2,6,1
WITNESS_TUPLE=(1,6,0,0)

def sha(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    job=next(json.loads(line) for line in JOBS.read_text().splitlines()
             if json.loads(line).get('job_id')=='spherical_6_86_mirror')
    if job['operation_mask']!=BIT or job['space']!='spherical' or job['knot_type']:
        raise SystemExit('unexpected eligible property metadata')
    records=json.loads(DATA.read_text())['records']; rec=next(r for r in records if r['id']=='6_86')
    g=rec['gauss']; word=list(g['visits']); signs=g['signs']; exterior=list(g['exterior'])
    def encode(w,sg,e):return f"{' '.join(map(str,w))}|{sg}|{' '.join(map(str,e))}"
    if encode(word,signs,exterior)!=job['source_code']:raise SystemExit('source row does not match eligible job')
    mirror_word,mirror_signs,mirror_exterior=core.sym.transform(word,signs,exterior,int(rec['crossings']),BIT)
    if encode(mirror_word,mirror_signs,mirror_exterior)!=job['target_code']:
        raise SystemExit('transformed diagram does not match eligible target')
    rows=[]
    for label,w,sg,e in [('source_g0',word,signs,exterior),('mirror_g1',mirror_word,mirror_signs,mirror_exterior)]:
        eq,nvar,projection=core.equations(w,sg,e,P,S,T,True)
        affine=core.lin.solve_affine(eq,nvar,P)
        if affine is None:raise SystemExit(f'{label} has no colorings')
        point,basis=affine;dim=len(basis)
        if dim>3:raise SystemExit(f'{label} nullity {dim} exceeds exhaustive-check guard 3')
        profile=core.direct_profile(w,sg,e,P,S,T,True)
        total=sum(profile.values())
        expected=P**dim
        if total!=expected:raise SystemExit(f'{label}: profile multiplicity {total} != full-coloring count {expected}')
        rows.append({'label':label,'visits':w,'signs':sg,'exterior_arcs':e,'variable_count':nvar,'equation_count':len(eq),'solution_dimension':dim,'full_colorings_enumerated':total,'nonzero_profile_tuple_count':len(profile),'witness_tuple':list(WITNESS_TUPLE),'witness_tuple_multiplicity':profile.get(WITNESS_TUPLE,0)})
    if [(r['variable_count'],r['equation_count'],r['solution_dimension'],r['full_colorings_enumerated'],r['witness_tuple_multiplicity']) for r in rows] != [(20,25,2,121,1),(20,25,1,11,0)]:
        raise SystemExit('direct enumeration differs from expected independently reported dimensions/counts')
    out=HERE/'results/direct_6_86_mirror_verification.json'
    pins=[DATA,JOBS,Path(core.__file__),Path(core.lin.__file__),Path(core.w1.__file__),Path(core.sym.__file__),Path(core.lin.audit.__file__)]
    result={'schema':'full-coloring-verification-6_86-mirror-v1','property':{'space':'spherical','id':'6_86','operation':'mirror','operation_mask':BIT,'parameter':{'p':P,'s':S,'t':T},'eligible_job_id':job['job_id'],'source_code':job['source_code'],'target_code':job['target_code']},'method':'For each of the source (transform index 0) and target (index 1) diagrams, solve the finite-field linear system, enforce solution-dimension <=3, enumerate every affine solution, project to the existing spherical profile, and sum fiber multiplicities. This is a bounded full-coloring verification of the profile witness, not a new knot-equivalence proof.','profile_witness_tuple':list(WITNESS_TUPLE),'profiles':rows,'conclusion':'The source has one coloring with the witness tuple; the mirror target has none. Thus this p=11 shadow profile obstructs spherical mirror equivalence, conditional on the reviewed shadow-biquandle invariance.','input_hashes':{str(p):sha(p) for p in pins},'screen_summary_sha256':sha(RUN_SUMMARY)}
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'output':str(out),'sha256':sha(out),'profiles':[(r['label'],r['solution_dimension'],r['full_colorings_enumerated'],r['witness_tuple_multiplicity']) for r in rows]},indent=2))
if __name__=='__main__':main()
