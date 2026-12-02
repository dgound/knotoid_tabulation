#!/usr/bin/env python3
"""Bind exact case codes and serialize verified H-graph presentations for native S_n screen."""
from __future__ import annotations
import hashlib, json, re, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
U=BASE.parent
STRUCT=U/'resolution_37'/'structure'
TASK=BASE/'root_task_manifest.json'
CASES=BASE/'cases36.json'
INPUT36=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/symmetry_recomputation_20261201/up_to_reversal/saved_representatives_remaining36/root_input_verification.json')
RESIDUALS=U/'resolution_37'/'w1'/'planar_residuals.jsonl'
S3B=STRUCT/'hgraph_s3_batch.json'
S4=STRUCT/'hgraph_s4_all.json'
PILOT=STRUCT/'hgraph_extraction_pilot.py'
S3SCRIPT=STRUCT/'hgraph_s3_pilot.py'
ROT_DIAG=STRUCT/'hgraph_rotation_diagnostic.py'
S4SCRIPT=STRUCT/'hgraph_s4_batch.py'
HINV=STRUCT/'H_GRAPH_INVARIANT.md'
HGROUP=STRUCT/'H_GROUP_RESULTS.md'

sys.path.insert(0,str(STRUCT))
import hgraph_extraction_pilot as hgraph
import hgraph_s3_pilot as s3

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parse_code(s):
 v,sg,e=s.split('|')
 return tuple(int(x) for x in re.split(r'[ ,]+',v.strip()) if x),sg,tuple(sorted(set(int(x) for x in re.split(r'[ ,]+',e.strip()) if x)))
def code_text(gc): return ','.join(map(str,gc[0]))+'|'+gc[1]+'|'+','.join(map(str,gc[2]))
def bit_transform(gc,bit):
 v,sg,ext=gc;v=list(v);ext=list(ext);n=len(sg)
 if bit&4:v.reverse();ext=[2*n-x for x in ext]
 if bit&1:v=[-x for x in v]
 if bool(bit&1)^bool(bit&2):sg=''.join('+' if c=='-' else '-' for c in sg)
 mp={};order=[];out=[]
 for x in v:
  a=abs(x)
  if a not in mp:mp[a]=len(mp)+1;order.append(a)
  out.append(mp[a] if x>0 else -mp[a])
 return tuple(out),''.join(sg[a-1] for a in order),tuple(sorted(set(ext)))
def wordstr(w): return ' '.join(str(int(x)) for x in w) if w else '-'
def write_case(label,source_code,extraction,target_code=None):
 emb=extraction['embedding']; d=hgraph.relation_data(emb['edge_words'],emb['signs'])
 orig_gens=sorted({g for arr in d['generator_names'].values() for g in arr})
 orig_rels=[r['word'][:] for r in d['crossing_relators']]+[d['tail_vertex_relator'][:],d['head_vertex_relator'][:],d['infinity_vertex_relator'][:]]
 edge_starts={edge:d['generator_names'][edge][0] for edge in hgraph.EDGES}
 edge_ends={edge:d['generator_names'][edge][-1] for edge in hgraph.EDGES}
 peripherals={'tail':[[edge_starts['zero']],[edge_starts['minus_tail']],[edge_starts['plus_tail']]],'head':[[edge_ends['zero']],[edge_ends['plus_head']],[edge_ends['minus_head']]]}
 free,rels,pafter,images,trace=s3.safe_tietze(orig_gens,orig_rels,peripherals)
 free_idx={g:i for i,g in enumerate(free)}; orig_idx={g:i for i,g in enumerate(orig_gens)}
 def remap_word(w,lookup):
  return [((1 if x>0 else -1)*(lookup[abs(x)]+1)) for x in w]
 orig_rows=[remap_word(w,orig_idx) for w in orig_rels]
 reduced_rows=[remap_word(w,free_idx) for w in rels]
 image_rows=[remap_word(images[g],free_idx) for g in orig_gens]
 periph_rows={k:[remap_word(w,free_idx) for w in pafter[k]] for k in ('tail','head')}
 edge_ids=[orig_idx[edge_starts[e]] for e in hgraph.EDGES]
 lines=[f'CASE\t{label}',f'META\t{len(orig_gens)}\t{len(free)}\t{len(orig_rows)}\t{len(reduced_rows)}',
        'SOURCE\t'+source_code.replace('\t',' '),
        'ORIG_IDS\t'+' '.join(map(str,orig_gens)),
        'FREE_IDS\t'+' '.join(map(str,free)),
        'EDGE_START\t'+' '.join(map(str,edge_ids))]
 for w in orig_rows: lines.append('OR\t'+str(len(w))+'\t'+wordstr(w))
 for w in reduced_rows: lines.append('RR\t'+str(len(w))+'\t'+wordstr(w))
 for i,w in enumerate(image_rows): lines.append(f'IM\t{i}\t{len(w)}\t'+wordstr(w))
 for k in ('tail','head'):
  for i,w in enumerate(periph_rows[k]): lines.append(f'P{k.upper()}\t{i}\t{len(w)}\t'+wordstr(w))
 (HERE/'inputs'/f'{label}.txt').write_text('\n'.join(lines)+'\n')
 return {'id':label,'source_code':source_code,'target_bit7_code':target_code,'source_code_matches_root':True,'initial_generators':len(orig_gens),'free_generators':len(free),'free_generator_ids':free,'original_relator_count':len(orig_rows),'reduced_relator_count':len(reduced_rows),'reduced_relator_lengths':[len(x) for x in rels],'original_relator_lengths':[len(x) for x in orig_rels],'original_generators':orig_gens,'edge_start_original_generator_ids':{edge:edge_starts[edge] for edge in hgraph.EDGES},'original_relators':orig_rels,'reduced_relators':rels,'reconstruction_words':{str(g):images[g] for g in orig_gens},'peripheral_reconstruction_words':pafter,'Tietze_eliminations':trace,'input_file':str(HERE/'inputs'/f'{label}.txt'),'input_file_sha256':sha(HERE/'inputs'/f'{label}.txt')}

def prior_s4_profile(old):
 return old.get('full_edge_profile',old.get('full_edge_profile_cycle_types_plus_tail_head'))

def main():
 task=json.loads(TASK.read_text()); cases=json.loads(CASES.read_text())['cases']; roots=json.loads(INPUT36.read_text())
 if sha(INPUT36)!=task['input36_sha256']: raise ValueError('input36 root hash mismatch')
 residual_by={}
 for line in RESIDUALS.read_text().splitlines():
  r=json.loads(line); residual_by[r['id']]=r['source_code']
 s3_data=json.loads(S3B.read_text())['cases']; s4_data=json.loads(S4.read_text())['results']
 case_by={r['id']:r for r in cases}
 if len(case_by)!=36: raise ValueError('expected 36 exact input rows')
 controls={'4_93':'-1 2 -3 1 -4 3 -2 4|-++-|1 3 6','5_100':'-1 -2 2 3 -4 1 -5 4 -3 5|-+++-|2','5_99':residual_by['5_99']}
 out=[]
 for ident,case in case_by.items():
  source=case['source_code']
  if ident not in residual_by or parse_code(source)!=parse_code(residual_by[ident]): raise ValueError(f'{ident}: source mismatch with exact 36 residual input')
  extraction=s3_data[ident]['extraction']
  if extraction.get('status')!='unique_embedding': raise ValueError(f'{ident}: no unique genus-zero/exterior embedding')
  target=code_text(bit_transform(parse_code(source),7))
  if target!=case['target_code']: raise ValueError(f'{ident}: independent bit7 target mismatch')
  record=write_case(ident,source,extraction,target)
  old=s4_data[ident]['s4']
  old_free=old.get('free_generators',old.get('free_generators_after_tietze'))
  if old.get('status')!='complete' or old_free!=record['free_generators'] or old.get('reduced_relators')!=record['reduced_relators']:
   raise ValueError(f'{ident}: prior S4 presentation disagrees with reconstructed source')
  if old.get('original_generator_reconstruction')!={k:v for k,v in record['reconstruction_words'].items()}:
   raise ValueError(f'{ident}: prior S4 reconstruction mismatch')
  record['prior_s3_status']=s3_data[ident]['s3']['status'];record['prior_s3_profile_hash']=hashlib.sha256(json.dumps(s3_data[ident]['s3']['full_edge_profile'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
  record['prior_s4_profile_hash']=hashlib.sha256(json.dumps(prior_s4_profile(old),sort_keys=True,separators=(',',':')).encode()).hexdigest()
  record['prior_s4_weighted_homomorphisms']=old['total_homomorphisms']
  out.append(record)
 # Positive controls are serialized from the exact already-screened codes, not included in the remaining-36 batch.
 for ident,source in controls.items():
  rec=s3_data[ident]['extraction']
  record=write_case('CONTROL_'+ident,source,rec,code_text(bit_transform(parse_code(source),7)))
  old3=s3_data[ident]['s3'];old4=s4_data[ident]['s4']
  if record['free_generators']!=4 or old3['status']!='complete' or old4['status']!='complete': raise ValueError(f'{ident}: regression fixture incomplete')
  record['positive_control']=True;record['prior_s3_profile_hash']=hashlib.sha256(json.dumps(old3['full_edge_profile'],sort_keys=True,separators=(',',':')).encode()).hexdigest();record['prior_s4_profile_hash']=hashlib.sha256(json.dumps(prior_s4_profile(old4),sort_keys=True,separators=(',',':')).encode()).hexdigest();record['prior_s3_weighted_homomorphisms']=old3['total_homomorphisms'];record['prior_s4_weighted_homomorphisms']=old4['total_homomorphisms'];out.append(record)
 summary={'schema':'hgraph-s5-input-preflight-v1','case_count36':36,'control_count':3,'input36_path':str(INPUT36),'input36_sha256':sha(INPUT36),'root_task_manifest_path':str(TASK),'root_task_manifest_sha256':sha(TASK),'cases36_derived_path':str(CASES),'cases36_derived_sha256':sha(CASES),'residuals_path':str(RESIDUALS),'residuals_sha256':sha(RESIDUALS),'s3_batch_sha256':sha(S3B),'s4_all_sha256':sha(S4),'hgraph_converter_sha256':sha(PILOT),'hgraph_s3_reducer_sha256':sha(S3SCRIPT),'rotation_diagnostic_script_sha256':sha(ROT_DIAG),'s4_batch_script_sha256':sha(S4SCRIPT),'H_GRAPH_INVARIANT_sha256':sha(HINV),'H_GROUP_RESULTS_sha256':sha(HGROUP),'records':out,'rank_distribution':{str(k):sum(r['free_generators']==k for r in out if not r.get('positive_control')) for k in sorted({r['free_generators'] for r in out if not r.get('positive_control')})},'reduced_relator_count_distribution':{str(k):sum(r['reduced_relator_count']==k for r in out if not r.get('positive_control')) for k in sorted({r['reduced_relator_count'] for r in out if not r.get('positive_control')})},'s5_raw_assignment_count_per_case':{str(r['free_generators']):120**r['free_generators'] for r in out[:36]},'conjugacy_reduced_assignments_per_case':{str(r['free_generators']):7*(120**(r['free_generators']-1)) for r in out[:36]},'scope_note':'Unique accepted genus-zero H embeddings and exact exterior choices were inherited from the reviewed S3/S4 extraction. The abstract group profile is coarse; this does not assert that compactification or marked route/exterior data lose all planar information.'}
 (HERE/'preflight.json').write_text(json.dumps(summary,indent=2)+'\n')
 print('preflight complete',summary['rank_distribution'],summary['reduced_relator_count_distribution'])

if __name__=='__main__':main()
