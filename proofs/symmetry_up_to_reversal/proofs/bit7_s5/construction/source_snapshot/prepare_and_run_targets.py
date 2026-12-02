#!/usr/bin/env python3
"""Sequential target H extraction and S5 profile cross-check; outputs are TARGET_-prefixed only."""
import json,hashlib,sys,time,subprocess
from pathlib import Path
from collections import Counter
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694')
U=W/'symmetry_recomputation_20261201/up_to_reversal'
BASE=U/'saved_representatives_remaining36/root_input_verification.json'
CASES=U/'planar_exterior_s5_20261201/cases36.json'
S5=U/'planar_exterior_s5_20261201/s5'; OUT=U/'planar_exterior_s5_20261201/root_checks'
STRUCT=U/'resolution_37/structure'; BIN=S5/'symmetric_group_profile'
sys.path.insert(0,str(STRUCT));sys.path.insert(0,str(S5));sys.path.insert(0,str(OUT))
import hgraph_s3_batch as builder
import prepare_inputs as prep
import audit_hgraph36 as audit

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def format_for_builder(raw):
 v,s,e=raw.split('|');return ' '.join(v.split(','))+'|'+s+'|'+' '.join(e.split(','))
def read_profile(p):
 prof={}
 for line in Path(p).read_text().splitlines():
  f=line.split('\t')
  if f[0]=='P':prof[tuple(f[1:8])]=int(f[8])
 return prof
def permute_profile(p):return {(k[0],k[4],k[3],k[2],k[1],k[6],k[5]):v for k,v in p.items()}
def main():
 root={x['id']:x for x in json.loads(BASE.read_text())['cases']};case_rows=[];manifest=[]
 for ident,x in root.items():
  code=format_for_builder(x['target_code']); ext=builder.find_embeddings('TARGET_'+ident,code,time.monotonic()+30)
  if ext.get('status')!='unique_embedding':
   rec={'id':ident,'status':'target_extraction_'+ext.get('status'),'reason':ext.get('reason'),'candidate_lane_orders':ext.get('candidate_lane_orders')};manifest.append(rec);print(json.dumps({'progress':f'{len(manifest)}/36',**rec}),flush=True);continue
  emb=ext['embedding'];v,sg,e=audit.parse(x['target_code']); n=len(sg)
  zero=[z for z in emb['edge_words']['zero'] if abs(z)<=n]
  signs=''.join(emb['signs'])
  faces,boundary=audit.independent_h_boundary(emb['edge_words'],list(signs),n,emb['tail_reversed'],emb['head_reversed'],emb['infinity_order_indices'])
  checks={'zero_restricts_to_exact_target':zero==list(v),'sign_prefix_matches_target':signs[:n]==sg,'outer_boundary_equals_exact_target_exterior':boundary==list(e),'genus_zero':faces==len(signs)+4,'face_count_matches_builder':faces==emb['faces']}
  if not all(checks.values()):
   rec={'id':ident,'status':'target_geometry_failed','checks':checks,'boundary':boundary,'target_exterior':list(e)};manifest.append(rec);print(json.dumps({'progress':f'{len(manifest)}/36',**rec}),flush=True);continue
  outrec=prep.write_case('TARGET_'+ident,x['target_code'],ext)
  infile=S5/'inputs'/f'TARGET_{ident}.txt'
  src,meta,ors=audit.parse_serialized(infile);gens,rels=audit.relation_data(emb['edge_words'],list(signs))
  checks['independent_original_relators_match_serialized']=src==x['target_code'] and ors==rels and meta[0]==len({g for vv in gens.values() for g in vv}) and meta[2]==len(rels)
  if not checks['independent_original_relators_match_serialized']:
   rec={'id':ident,'status':'target_relators_failed','checks':checks,'input_sha256':sha(infile)};manifest.append(rec);print(json.dumps({'progress':f'{len(manifest)}/36',**rec}),flush=True);continue
  outfile=OUT/'target_profiles'/f'TARGET_{ident}_S5.tsv';outfile.parent.mkdir(exist_ok=True)
  cap=12096000;cmd=[str(BIN),'5',str(infile),str(outfile),'60',str(cap)]
  t=time.time();p=subprocess.run(cmd,capture_output=True,text=True,timeout=75)
  if p.returncode!=0:
   rec={'id':ident,'status':'target_profile_'+str(p.returncode),'input_sha256':sha(infile),'output_path':str(outfile),'stdout':p.stdout,'stderr':p.stderr};manifest.append(rec);print(json.dumps({'progress':f'{len(manifest)}/36',**rec}),flush=True);continue
  report={x['id']:x for x in manifest}
  status='target_profile_complete';permutation_match=None;sourcepath=None;diff_count=None
  # Candidate source profiles come from primary standard or alternate standard paths, if already emitted.
  options=[OUT/'primary_profiles'/f'{ident}_S5.tsv',S5/'results'/f'{ident}_S5.tsv',S5/'regression_outputs'/f'{ident}_S5.tsv']
  sourcepath=next((q for q in options if q.exists()),None)
  if sourcepath:
   sp=read_profile(sourcepath);tp=read_profile(outfile);pred=permute_profile(sp);diff_count=sum(pred.get(k,0)!=tp.get(k,0) for k in set(pred)|set(tp));permutation_match=(diff_count==0)
  rec={'id':ident,'status':status,'checks':checks,'target_input_path':str(infile),'target_input_sha256':sha(infile),'target_profile_path':str(outfile),'target_profile_sha256':sha(outfile),'target_profile_summary':p.stdout.strip(),'source_profile_path':str(sourcepath) if sourcepath else None,'source_profile_sha256':sha(sourcepath) if sourcepath else None,'profile_transform_mismatch_keys':diff_count,'profile_transform_matches':permutation_match,'command':cmd,'extraction':{'status':ext['status'],'lane_orders':ext.get('candidate_lane_orders'),'embedding_faces':faces,'merged_outer_boundary':boundary,'edge_words':emb['edge_words'],'crossing_signs':signs}}
  manifest.append(rec);print(json.dumps({'progress':f'{len(manifest)}/36','id':ident,'status':status,'elapsed':round(time.time()-t,3),'profile_match':permutation_match},separators=(',',':')),flush=True)
  with (OUT/'target_progress.jsonl').open('a') as f:f.write(json.dumps(rec,separators=(',',':'))+'\n')
 (OUT/'target_run_manifest.json').write_text(json.dumps({'schema':'target-hgraph-s5-validation-v1','scope':'36 exact bit7 targets; each H extraction independently exterior/genus checked; S5 target profiles for transformed edge-profile validation','source_root_input':str(BASE),'source_root_sha256':sha(BASE),'helper':str(BIN),'helper_sha256':sha(BIN),'cases':manifest},indent=2)+'\n')
 print('target batch done',len(manifest),flush=True)
if __name__=='__main__':main()
