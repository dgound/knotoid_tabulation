#!/usr/bin/env python3
"""Try bounded safe-Tietze order variants on target H presentations; preserve original relations."""
import json,random,hashlib,sys,time,copy
from pathlib import Path
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694')
U=W/'symmetry_recomputation_20261201/up_to_reversal'; BASE=U/'saved_representatives_remaining36/root_input_verification.json'
OUT=U/'planar_exterior_s5_20261201/root_checks'; S5=OUT.parent/'s5'; TARGETS=OUT/'target_run_manifest.json'; ALT=OUT/'target_altinputs'; ALT.mkdir(exist_ok=True)
STRUCT=U/'resolution_37/structure';sys.path.insert(0,str(STRUCT));sys.path.insert(0,str(OUT));import hgraph_s3_pilot as s3;import hgraph_s3_batch as builder;import audit_hgraph36 as audit

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def wordstr(w):return ' '.join(map(str,w)) if w else '-'
def remap(w,lookup):return [(1 if x>0 else -1)*(lookup[abs(x)]+1) for x in w]
def candidates(relators,ncross):
 r=copy.deepcopy(relators); seen=set();out=[]
 def add(name,order):
  key=tuple(tuple(w) for w in order)
  if key not in seen:seen.add(key);out.append((name,copy.deepcopy(order)))
 add('base',r);add('reverse',list(reversed(r)))
 vf=r[ncross:]+r[:ncross];add('vertices_first',vf)
 add('vertices_first_reverse',list(reversed(vf)))
 for base_name,arr in [('base',r),('vertices_first',vf)]:
  for k in range(1,len(arr)):add(f'{base_name}_cyclic_{k}',arr[k:]+arr[:k])
 rng=random.Random(20261201+len(r))
 for j in range(32):
  arr=copy.deepcopy(r);rng.shuffle(arr);add(f'fixed_shuffle_{j:02d}',arr)
 return out

def serialize(label,source,gens,free,orig_rels,reduced,pafter,images,edge_starts):
 orig_ids=sorted(gens);orig_idx={g:i for i,g in enumerate(orig_ids)};free_idx={g:i for i,g in enumerate(free)}
 orig_rows=[remap(w,orig_idx) for w in orig_rels];red_rows=[remap(w,free_idx) for w in reduced];image_rows=[remap(images[g],free_idx) for g in orig_ids]
 pt=[remap(w,free_idx) for w in pafter['tail']];ph=[remap(w,free_idx) for w in pafter['head']];edge_ids=[orig_idx[edge_starts[k]] for k in audit.EDGES]
 lines=[f'CASE\t{label}',f'META\t{len(orig_ids)}\t{len(free)}\t{len(orig_rows)}\t{len(red_rows)}','SOURCE\t'+source,'ORIG_IDS\t'+' '.join(map(str,orig_ids)),'FREE_IDS\t'+' '.join(map(str,free)),'EDGE_START\t'+' '.join(map(str,edge_ids))]
 for w in orig_rows:lines.append(f'OR\t{len(w)}\t'+wordstr(w))
 for w in red_rows:lines.append(f'RR\t{len(w)}\t'+wordstr(w))
 for i,w in enumerate(image_rows):lines.append(f'IM\t{i}\t{len(w)}\t'+wordstr(w))
 for k,rows in [('PTAIL',pt),('PHEAD',ph)]:
  for i,w in enumerate(rows):lines.append(f'{k}\t{i}\t{len(w)}\t'+wordstr(w))
 return '\n'.join(lines)+'\n'

def main():
 target_data=json.load(open(TARGETS)); records=[]; parent=json.loads(BASE.read_text())['cases']; byid={x['id']:x for x in parent}; profs=OUT/'target_profiles'
 rank5=[x for x in target_data['cases'] if x['status']=='target_profile_2']
 for idx,r in enumerate(rank5,1):
  ident=r['id']; geom=r.get('extraction')
  if not geom:
   raw=byid[ident]['target_code'];v0,s0,e0=raw.split('|');code=' '.join(v0.split(','))+'|'+s0+'|'+' '.join(e0.split(','));geom=builder.find_embeddings('TARGET_'+ident,code,time.monotonic()+30)['embedding']
  edge=geom['edge_words']; signs=list(geom.get('crossing_signs',geom.get('signs'))); n=len(audit.parse(byid[ident]['target_code'])[1])
  gen_dict,original_rels=audit.relation_data(edge,signs);gens=sorted({g for arr in gen_dict.values() for g in arr})
  # Separate endpoint/infinity relators from crossings exactly as in H presentation convention.
  ncross=len(signs);cross=original_rels[:ncross];vertices=original_rels[ncross:]
  edge_starts={k:gen_dict[k][0] for k in audit.EDGES}
  periph={'tail':[[edge_starts['zero']],[edge_starts['minus_tail']],[edge_starts['plus_tail']]],'head':[[gen_dict['zero'][-1]],[gen_dict['plus_head'][-1]],[gen_dict['minus_head'][-1]]]}
  start=time.monotonic();best=None;tested=[]
  for name,ordered in candidates(original_rels,ncross):
   if time.monotonic()-start>2:break
   free,red,pafter,images,trace=s3.safe_tietze(copy.deepcopy(gens),copy.deepcopy(ordered),copy.deepcopy(periph))
   length=sum(len(w) for w in red)+sum(len(w) for w in images.values())+sum(len(w) for arr in pafter.values() for w in arr)
   score=(len(free),length,name)
   # safe_tietze only eliminates a generator solved once from a relator; the native helper later checks every accepted assignment against all original relators.
   reconstruct_ok=all(step.get('eliminated') in gens for step in trace)
   if not reconstruct_ok:raise ValueError(f'{ident}: malformed elimination trace for {name}')
   tested.append({'variant':name,'free_rank':len(free),'word_length_score':length,'trace_steps':len(trace)})
   if best is None or score<best['score']:
    best={'score':score,'variant':name,'free':free,'red':red,'pafter':pafter,'images':images,'trace':trace,'reconstruction_ok':reconstruct_ok}
   if len(free)<=4 and name=='base':break
  if best is None:raise ValueError('no Tietze variant')
  label='TARGET_'+ident+'_ALT';text=serialize(label,byid[ident]['target_code'],gens,best['free'],original_rels,best['red'],best['pafter'],best['images'],edge_starts)
  outfile=ALT/f'{label}.txt';outfile.write_text(text)
  # The old and alternative input must have identical exact original OR rows.
  oldsource,oldmeta,oldor=audit.parse_serialized(S5/'inputs'/f'TARGET_{ident}.txt');newsource,newmeta,newor=audit.parse_serialized(outfile)
  orig_map={g:i for i,g in enumerate(gens)};expected=[audit_relation_remap(w,orig_map) for w in original_rels]
  if oldor!=newor or newor!=expected or newsource!=byid[ident]['target_code']:raise ValueError(f'{ident}: alternate source/original OR mismatch')
  meta={'id':ident,'variant':best['variant'],'rank':len(best['free']),'word_length_score':best['score'][1],'candidate_variants_tested':len(tested),'trace':best['trace'],'safe_reconstruction_original_relators':best['reconstruction_ok'],'input_path':str(outfile),'input_sha256':sha(outfile),'tested':tested,'source_code':byid[ident]['target_code'],'original_relator_count':len(original_rels),'original_relator_hash':hashlib.sha256(json.dumps(original_rels,separators=(',',':')).encode()).hexdigest()}
  if len(best['free'])<=4:
   outp=profs/f'TARGET_{ident}_S5_ALT.tsv';cmd=[str(S5/'symmetric_group_profile'),'5',str(outfile),str(outp),'60','12096000']
   cp=__import__('subprocess').run(cmd,capture_output=True,text=True,timeout=75);meta.update({'profile_command':cmd,'profile_returncode':cp.returncode,'profile_stdout':cp.stdout.strip(),'profile_stderr':cp.stderr.strip(),'profile_path':str(outp) if outp.exists() else None,'profile_sha256':sha(outp) if outp.exists() else None})
  records.append(meta);print(json.dumps({'progress':f'{idx}/{len(rank5)}','id':ident,'variant':best['variant'],'rank':len(best['free']),'tested':len(tested),'profile':meta.get('profile_returncode')},separators=(',',':')),flush=True)
 result={'schema':'bounded-alternative-safe-tietze-targets-v1','scope':'Only target presentations whose initial safe normalizer had free rank5; at most 32 seeded shuffles plus base/reverse/vertex-first/cyclic orders per case, 2s limit per case','input_manifest':str(TARGETS),'input_manifest_sha256':sha(TARGETS),'records':records}
 (OUT/'target_alt_tietze_manifest.json').write_text(json.dumps(result,indent=2)+'\n')
 print('done',json.dumps({'cases':len(records),'rank4':sum(r['rank']<=4 for r in records),'rank5':sum(r['rank']>4 for r in records)}),flush=True)
def audit_relation_remap(w,mp):return [(1 if x>0 else -1)*(mp[abs(x)]+1) for x in w]
if __name__=='__main__':main()
