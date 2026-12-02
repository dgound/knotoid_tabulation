#!/usr/bin/env python3
"""Run normalized source presentations through S3/S4 helper and compare golden profiles."""
import json,hashlib,subprocess
from pathlib import Path
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694');U=W/'symmetry_recomputation_20261201/up_to_reversal';OUT=U/'planar_exterior_s5_20261201/root_checks';S5=OUT.parent/'s5';BIN=S5/'symmetric_group_profile'
G3=U/'resolution_37/structure/hgraph_s3_batch.json';G4=U/'resolution_37/structure/hgraph_s4_all.json'
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parse_output(p):
 h={};prof={}
 for l in Path(p).read_text().splitlines():
  f=l.split('\t')
  if f[0]=='P':prof[tuple(f[1:8])]=int(f[8])
  elif len(f)>1:h[f[0]]=f[1]
 return h,prof
def convert_golden(rows):
 out={}
 for r in rows:
  k=tuple(','.join(map(str,x)) for x in r['cycle_types'])+(str(r['tail_order']),str(r['head_order']))
  out[k]=r['count']
 return out

def main():
 pre=json.load(open(S5/'preflight.json'));records=[]
 gold3=json.load(open(G3))['cases'];gold4=json.load(open(G4))['results'];outdir=OUT/'source_s3_s4_profiles';outdir.mkdir(exist_ok=True)
 for i,rec in enumerate([x for x in pre['records'] if not x.get('positive_control')],1):
  ident=rec['id'];casefile=Path(rec['input_file']);case=[]
  for deg,normalized,gold in [(3,3*(6**(rec['free_generators']-1)),convert_golden(gold3[ident]['s3']['full_edge_profile'])),(4,5*(24**(rec['free_generators']-1)),convert_golden(gold4[ident]['s4'].get('full_edge_profile_cycle_types_plus_tail_head',gold4[ident]['s4'].get('full_edge_profile',[]))))]:
   outfile=outdir/f'{ident}_S{deg}.tsv';cmd=[str(BIN),str(deg),str(casefile),str(outfile),'60',str(normalized)]
   p=subprocess.run(cmd,capture_output=True,text=True,timeout=75)
   if p.returncode!=0:raise RuntimeError(f'{ident} S{deg} failed: {p.stdout} {p.stderr}')
   h,profile=parse_output(outfile)
   if h.get('status')!='complete':raise RuntimeError(f'{ident} S{deg} incomplete {h}')
   diffs=[k for k in set(profile)|set(gold) if profile.get(k,0)!=gold.get(k,0)]
   weighted=int(h['weighted_homomorphism_count']);sprofile=sum(profile.values())
   case.append({'degree':deg,'status':h['status'],'profile_entries':len(profile),'weighted_homomorphisms':weighted,'profile_count_sum':sprofile,'profile_sum_matches_weighted_total':sprofile==weighted,'golden_profile_sha256':hashlib.sha256(json.dumps(sorted(gold.items()),separators=(',',':')).encode()).hexdigest(),'computed_profile_sha256':hashlib.sha256(json.dumps(sorted(profile.items()),separators=(',',':')).encode()).hexdigest(),'golden_mismatch_keys':len(diffs),'first_mismatch':list(diffs[0]) if diffs else None,'output_path':str(outfile),'output_sha256':sha(outfile),'normalized_assignment_count':normalized})
  records.append({'id':ident,'input_path':str(casefile),'input_sha256':sha(casefile),'group_checks':case});print(json.dumps({'progress':f'{i}/36','id':ident,'S3_mismatches':case[0]['golden_mismatch_keys'],'S4_mismatches':case[1]['golden_mismatch_keys']},separators=(',',':')),flush=True)
 result={'schema':'independent-s3-s4-golden-profile-check-v1','scope':'36 source H presentations; native profile helper rerun at full conjugacy-normalized assignment counts; compare every profile key/count with saved S3 and S4 golden screens','helper':str(BIN),'helper_sha256':sha(BIN),'preflight':str(S5/'preflight.json'),'preflight_sha256':sha(S5/'preflight.json'),'golden_s3':str(G3),'golden_s3_sha256':sha(G3),'golden_s4':str(G4),'golden_s4_sha256':sha(G4),'records':records,'case_count':len(records),'s3_mismatches':sum(r['group_checks'][0]['golden_mismatch_keys']>0 for r in records),'s4_mismatches':sum(r['group_checks'][1]['golden_mismatch_keys']>0 for r in records),'profile_sum_failures':sum(not g['profile_sum_matches_weighted_total'] for r in records for g in r['group_checks'])}
 p=OUT/'s3_s4_golden_audit.json';p.write_text(json.dumps(result,indent=2)+'\n');print('SUMMARY',json.dumps({k:result[k] for k in ('case_count','s3_mismatches','s4_mismatches','profile_sum_failures')},separators=(',',':')),flush=True)
if __name__=='__main__':main()
