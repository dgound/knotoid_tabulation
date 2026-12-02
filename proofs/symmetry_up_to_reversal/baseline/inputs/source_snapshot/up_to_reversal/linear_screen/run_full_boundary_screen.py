#!/usr/bin/env python3
"""Two-parameter Alexander shadow screen with full planar endpoint boundary data."""
from __future__ import annotations
import argparse, hashlib, importlib.util, itertools, json, sys, time
from pathlib import Path
U=Path(__file__).resolve().parents[1]
A=U.parents[0]
INV=A/'invariants'
sys.path.insert(0,str(INV))
import recompute_alexander_family as lin
import recompute_alexander_two_parameter as twop
import recompute_symmetry_screen as sym
OUT=Path(__file__).resolve().parent
RESIDUAL=U/'search/residual_jobs_after_tier2.jsonl'
AGG=U/'aggregate_up_to_reversal.py'
PLAN=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
PARAMS={3:[1,2],5:[1,2,3,4],7:[1,2,3,4,5,6],11:list(range(1,11)),13:list(range(1,13))}
ALL_PARAMS=[(p,s,t) for p,ss in PARAMS.items() for s in ss for t in range(1,p)]

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parse_gc(text):
 w,s,e=text.split('|');return (tuple(map(int,w.split())),s,tuple(sorted(map(int,e.split()))))
def gc_obj(code):return {'visits':list(code[0]),'signs':code[1],'exterior':list(code[2])}
def profile_full_boundary(word,signs,exterior,p,s,t):
 """Affine profile on (outer face, tail face, arc0, head face, final arc)."""
 eq,nvar,_=twop.equations(word,signs,exterior,p,s,t,False)
 faces,face_of,ext,arcs=lin.geometry(word,signs,exterior)
 proj=[arcs+ext,arcs+face_of[0,0],0,arcs+face_of[arcs-1,1],arcs-1]
 sol=lin.solve_affine(eq,nvar,p)
 if sol is None:return {'empty':True,'offset':[],'basis':[],'profile_dimension':None,'fiber_dimension':None,'ambient_dimension':len(proj)}
 point,basis=sol;pp=[point[j] for j in proj];pb=[[v[j] for j in proj] for v in basis]
 rref,pivots=lin.mod_rref(pb,len(proj),p);offset=[x%p for x in pp]
 for row,pivot in zip(rref,pivots):
  c=offset[pivot]
  if c:offset=[(x-c*y)%p for x,y in zip(offset,row)]
 return {'empty':False,'offset':offset,'basis':[list(x) for x in rref],'basis_pivots':pivots,'profile_dimension':len(rref),'fiber_dimension':len(basis)-len(rref),'ambient_dimension':len(proj)}
def transforms(code):
 n=len(code[1]);return [sym.transform(list(code[0]),code[1],list(code[2]),n,b) for b in range(8)]
def case_mismatch(code,p,s,t):
 words=transforms(code); profiles=[profile_full_boundary(w,sg,e,p,s,t) for w,sg,e in words]
 for g in range(8):
  h=g^7;w=lin.mismatch_witness(profiles[g],profiles[h],p)
  if w:return {'g':g,'g_xor_7':h,'witness':w,'profile_g':profiles[g],'profile_g_xor_7':profiles[h]}
 return None
def encode_code(c):return f"{' '.join(map(str,c[0]))}|{c[1]}|{' '.join(map(str,c[2]))}"
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--benchmark',action='store_true');args=ap.parse_args()
 records={r['id']:r for r in json.loads(PLAN.read_text())['records']}
 residual=[json.loads(x) for x in RESIDUAL.read_text().splitlines() if x]
 if any(r['space']!='planar' or r['bit']!=7 for r in residual):raise ValueError('unexpected residual scope')
 spec=importlib.util.spec_from_file_location('uprev_agg_linear',AGG);agg=importlib.util.module_from_spec(spec);spec.loader.exec_module(agg)
 # Full parameter controls: two replay-verified bit-7 positives, plus planar R1.
 control_positive=[]
 final={r['id']:r for r in map(json.loads,(U/'up_to_reversal_per_diagram.jsonl').read_text().splitlines()) if r['space']=='planar'}
 for ident in ('4_93','5_575'):
  rec=records[ident];code=(tuple(rec['gauss']['visits']),rec['gauss']['signs'],tuple(rec['gauss']['exterior']))
  target=agg.transform(code[0],code[1],code[2],7)
  if final[ident]['rotation_up_to_reversal']!='yes' or final[ident]['operations']['rotation_up_to_reversal'][1]['status']!='yes':raise ValueError(f'missing bit7 positive control: {ident}')
  status=[];start=time.monotonic()
  for p,s,t in ALL_PARAMS:
   mismatch=case_mismatch(code,p,s,t)
   if mismatch:raise RuntimeError(f'positive control mismatch for {ident} at {(p,s,t)}: {mismatch}')
   status.append({'p':p,'s':s,'t':t,'all_8_xor_7_comparisons_match':True})
  control_positive.append({'id':ident,'bit':7,'source_code':gc_obj(code),'target_code':gc_obj((tuple(target['visits']),target['signs'],tuple(target['exterior']))),'parameter_count':len(status),'all_match':True,'seconds':round(time.monotonic()-start,3)})
 # Full boundary profile through the published planar R1 source/target fixture.
 r1_source=((-1,1),'-',(0,1,2));r1_target=((),'',(0,));r1=[];r1_start=time.monotonic()
 for p,s,t in ALL_PARAMS:
  a=profile_full_boundary(*r1_source,p,s,t);b=profile_full_boundary(*r1_target,p,s,t)
  if a!=b:raise RuntimeError(f'full-boundary R1 profile mismatch at {(p,s,t)}: {a} != {b}')
  r1.append({'p':p,'s':s,'t':t,'source_equals_target':True})
 r1_control={'fixture_source':gc_obj(r1_source),'fixture_target':gc_obj(r1_target),'parameter_count':len(r1),'all_match':True,'seconds':round(time.monotonic()-r1_start,3)}
 # A small timing sample before the full 39-row screen; benchmark mode exits here.
 sample_params=ALL_PARAMS[:8]
 sample_rows=residual[:3]
 benchmark_start=time.monotonic();sample_witnesses=0;sample_calls=0
 for job in sample_rows:
  code=parse_gc(job['source_code'])
  for p,s,t in sample_params:
   sample_calls+=1;m=case_mismatch(code,p,s,t)
   if m:sample_witnesses+=1;break
 benchmark={'sample_cases':len(sample_rows),'sample_parameters_per_case':len(sample_params),'profile_checks':sample_calls,'elapsed_seconds':round(time.monotonic()-benchmark_start,4),'profile_checks_per_second':round(sample_calls/max(1e-9,time.monotonic()-benchmark_start),2),'sample_witnessed_cases':sample_witnesses}
 if args.benchmark:
  benchmark_manifest={'schema':'full-boundary-linear-screen-benchmark-v1','controls':{'bit7_positive':control_positive,'planar_R1':r1_control},'benchmark':benchmark,'residual_sha256':sha(RESIDUAL),'implementation_sha256':sha(Path(__file__))}
  (OUT/'benchmark.json').write_text(json.dumps(benchmark_manifest,indent=2)+'\n')
  print(json.dumps(benchmark_manifest,indent=2));return
 # Full sweep: stop at the first exact mismatch per property, otherwise unknown.
 results=[];started=time.monotonic()
 for job in residual:
  code=parse_gc(job['source_code']);hit=None;checks=0
  target=parse_gc(job['target_code'])
  expected=agg.transform(list(code[0]),code[1],list(code[2]),job['crossings'],7)
  if (tuple(expected['visits']),expected['signs'],tuple(expected['exterior']))!=target:
   raise ValueError(f"residual target is not bit-7 transform: {job['id']}")
  for p,s,t in ALL_PARAMS:
   checks+=1;m=case_mismatch(code,p,s,t)
   if m:
    hit={'p':p,'s':s,'t':t,**m};break
  results.append({'space':'planar','id':job['id'],'crossings':job['crossings'],'operation':job['operation'],'bit':7,'status':'obstructed' if hit else 'unknown','parameters_checked':checks,'first_witness':hit,'source_code':job['source_code'],'target_code':job['target_code'],'evidence':{'profile':'full_boundary_affine_image','boundary_coordinates':['outer_region','tail_region','initial_arc_color','head_region','final_arc_color'],'family':'two-parameter Alexander-shadow','profile_definition_source':str(INV/'recompute_alexander_two_parameter.py'),'coefficient_fields':sorted(PARAMS),'first_mismatch_compares_all_g_xor_7':True}})
 out=OUT/'results.jsonl';out.write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in results))
 sources=[RESIDUAL,PLAN,AGG,INV/'recompute_alexander_two_parameter.py',INV/'recompute_alexander_family.py',INV/'recompute_symmetry_screen.py',INV/'pinned_solver/affine_orbit_audit.py',U/'up_to_reversal_per_diagram.jsonl',U/'search/verified_search_positive_evidence.jsonl']
 summary={'schema':'two-parameter-alexander-full-boundary-bit7-screen-v1','interpretation':'Only unequal full boundary affine profiles obstruct; equality remains UNKNOWN. No new coloring enumeration was used.','residual_count':len(residual),'status_counts':{'obstructed':sum(r['status']=='obstructed' for r in results),'unknown':sum(r['status']=='unknown' for r in results)},'new_obstruction_ids':[r['id'] for r in results if r['status']=='obstructed'],'parameters':{'fields':sorted(PARAMS),'nonzero_s_and_t':'all'},'profile_boundary':['outer_region','tail_region','initial_arc_color','head_region','final_arc_color'],'controls':{'bit7_known_positive':control_positive,'planar_R1':r1_control},'benchmark':benchmark,'runtime_seconds':round(time.monotonic()-started,3),'implementation_sha256':sha(Path(__file__)),'source_sha256':{str(p):sha(p) for p in sources},'results_path':str(out),'results_sha256':sha(out)}
 (OUT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
