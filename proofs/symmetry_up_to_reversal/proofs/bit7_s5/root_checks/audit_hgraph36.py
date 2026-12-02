#!/usr/bin/env python3
"""Independent binding and H-presentation audit for the 36 saved extractions."""
import json,csv,hashlib,re,sys
from pathlib import Path
from collections import defaultdict,Counter,deque
from tools.knotoid_plot.model import Diagram
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694')
U=W/'symmetry_recomputation_20261201/up_to_reversal'
BASE=U/'saved_representatives_remaining36/root_input_verification.json'
CASES=U/'planar_exterior_s5_20261201/cases36.json'
STRUCT=U/'resolution_37/structure'
BATCH=STRUCT/'hgraph_s3_batch.json'; DIAG=STRUCT/'hgraph_rotation_diagnostic.json'
RES=U/'resolution_37/w1/planar_residuals.jsonl'
CAT=Path('/Users/dimos/Documents/GitHub/knotoid_classification_code/output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt')
S5=U/'planar_exterior_s5_20261201/s5/inputs'
OUT=U/'planar_exterior_s5_20261201/root_checks'
EDGES=('zero','plus_tail','plus_head','minus_tail','minus_head')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(s):
 v,sg,e=s.split('|');return tuple(int(x) for x in re.split(r'[ ,]+',v.strip()) if x),sg,tuple(sorted(int(x) for x in re.split(r'[ ,]+',e.strip()) if x))
def fmt(v,s,e):return ','.join(map(str,v))+'|'+s+'|'+','.join(map(str,e))
def independent_revrot(v,sg,e):
 n=len(sg); mp={}; vv=[]; ss=[]
 for old in reversed(v):
  old=-old; a=abs(old)
  if a not in mp:mp[a]=len(mp)+1;ss.append(sg[a-1])
  vv.append((1 if old>0 else -1)*mp[a])
 return tuple(vv),''.join(ss),tuple(sorted(2*n-x for x in e))
def dual_paths(v,sg,e):
 d=Diagram(v,tuple(1 if s=='+' else -1 for s in sg),e);d.check_planar()
 face_of={dart:i for i,f in enumerate(d.faces) for dart in f}
 tail=face_of[(0,0)];head=face_of[(2*len(sg),1)]
 ext=[i for i,f in enumerate(d.faces) if {a for a,_ in f}==set(e)]
 assert len(ext)==1
 adj={i:[] for i in range(len(d.faces))}
 for a in range(2*len(sg)+1):
  f0,f1=face_of[(a,0)],face_of[(a,1)]
  if f0!=f1:adj[f0].append((f1,a));adj[f1].append((f0,a))
 def bfs(start,goal):
  q=deque([start]);prev={start:None};via={}
  while q:
   f=q.popleft()
   if f==goal:break
   for g,a in adj[f]:
    if g not in prev:prev[g]=f;via[g]=a;q.append(g)
  assert goal in prev
  out=[];f=goal
  while prev[f] is not None:out.append(via[f]);f=prev[f]
  return list(reversed(out))
 return {'tail_to_exterior':bfs(tail,ext[0]),'head_to_exterior':bfs(head,ext[0]),'tail_face':tail,'head_face':head,'exterior_face':ext[0],'faces':len(d.faces),'euler':d.euler_characteristic}
def make_events(v,sg,paths):
 d=Diagram(v,tuple(1 if s=='+' else -1 for s in sg),())
 face_of={dart:i for i,f in enumerate(d.faces) for dart in f}
 seq=paths['tail_to_exterior']+list(reversed(paths['head_to_exterior']));cur=paths['tail_face'];out=[]
 for j,a in enumerate(seq):
  right,left=face_of[(a,0)],face_of[(a,1)]
  if cur==right:delta,nxt=1,left
  elif cur==left:delta,nxt=-1,right
  else:raise ValueError('noncontiguous face route')
  out.append({'event':j,'arc':a,'delta':delta,'branch':'tail' if j<len(paths['tail_to_exterior']) else 'head'});cur=nxt
 assert cur==paths['head_face']
 return out
# Relator reconstruction independent of hgraph_extraction_pilot.
def relation_data(edge_words,signs):
 gen={}; cross=defaultdict(dict); nxt=1
 for edge in EDGES:
  word=edge_words[edge]; current=nxt;gen[edge]=[current];nxt+=1
  for visit in word:
   c=abs(visit)
   if visit>0:cross[c]['over']=current
   else:
    cross[c]['under_in']=current;current=nxt;nxt+=1;cross[c]['under_out']=current;gen[edge].append(current)
 rel=[]
 for c,s in enumerate(signs,1):
  o,u,v=cross[c]['over'],cross[c]['under_in'],cross[c]['under_out']
  rel.append([-o,u,o,-v] if s=='+' else [o,u,-o,-v])
 tail=[gen['zero'][0],gen['minus_tail'][0],gen['plus_tail'][0]]
 head=[-gen['zero'][-1],-gen['plus_head'][-1],-gen['minus_head'][-1]]
 inf=[gen['minus_tail'][-1],gen['plus_tail'][-1],-gen['plus_head'][0],-gen['minus_head'][0]]
 allr=rel+[tail,head,inf]
 return gen,allr

def parse_serialized(path):
 rows={'OR':[]};meta=None;source=None
 for line in path.read_text().splitlines():
  f=line.split('\t')
  if f[0]=='SOURCE':source=f[1]
  elif f[0]=='META':meta=list(map(int,f[1:]))
  elif f[0]=='OR':
   vals=[] if f[2]=='-' else list(map(int,f[2].split()))
   if len(vals)!=int(f[1]):raise ValueError('serialized OR length mismatch')
   rows['OR'].append(vals)
 return source,meta,rows['OR']

def independent_h_boundary(edge_words,signs,n_old,tr,hr,inf_order):
 # Rebuild the ribbon graph rotation system and merge faces over auxiliary edges.
 occ=defaultdict(dict)
 for edge,word in edge_words.items():
  for pos,val in enumerate(word):occ[abs(val)]['over' if val>0 else 'under']=(edge,pos)
 rotations={}
 for c,sign in enumerate(signs,1):
  oe,op=occ[c]['over'];ue,up=occ[c]['under']
  oi,oo=(oe,op,1),(oe,op+1,0);ui,uo=(ue,up,1),(ue,up+1,0)
  rotations[('x',c)]=[oo,uo,oi,ui] if sign=='+' else [oo,ui,oi,uo]
 tail=[('zero',0,0),('plus_tail',0,0),('minus_tail',0,0)]
 head=[('zero',len(edge_words['zero']),1),('minus_head',len(edge_words['minus_head']),1),('plus_head',len(edge_words['plus_head']),1)]
 inf=[('plus_tail',len(edge_words['plus_tail']),1),('plus_head',0,0),('minus_head',0,0),('minus_tail',len(edge_words['minus_tail']),1)]
 if tr:tail=[tail[0],tail[2],tail[1]]
 if hr:head=[head[0],head[2],head[1]]
 inf=[inf[0]]+[inf[i] for i in inf_order[1:]]
 rotations.update({('tail',0):tail,('head',0):head,('inf',0):inf})
 ports={p for edge,w in edge_words.items() for i in range(len(w)+1) for p in ((edge,i,0),(edge,i,1))}
 assert {p for row in rotations.values() for p in row}==ports
 succ={p:row[(i+1)%len(row)] for row in rotations.values() for i,p in enumerate(row)}
 opp=lambda p:(p[0],p[1],1-p[2]); nxt={p:succ[opp(p)] for p in ports}
 unseen=set(ports);faces=[]
 while unseen:
  start=min(unseen);p=start;f=[]
  while p in unseen:unseen.remove(p);f.append(p);p=nxt[p]
  assert p==start;faces.append(f)
 fid={p:i for i,f in enumerate(faces) for p in f};parent=list(range(len(faces)))
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 def union(a,b):
  a,b=find(a),find(b)
  if a!=b:parent[b]=a
 for edge,w in edge_words.items():
  if edge=='zero':continue
  for i in range(len(w)+1):union(fid[(edge,i,0)],fid[(edge,i,1)])
 sector=[fid[opp(p)] for p in inf]
 for f in sector[1:]:union(sector[0],f)
 outer=find(sector[0]);boundary=set();oldarc=0;z=edge_words['zero']
 for i in range(len(z)+1):
  if any(find(fid[('zero',i,e)])==outer for e in (0,1)):boundary.add(oldarc)
  if i<len(z) and abs(z[i])<=n_old:oldarc+=1
 return len(faces),sorted(boundary)

def main():
 base=json.loads(BASE.read_text()); cases=json.loads(CASES.read_text())['cases']; batch=json.loads(BATCH.read_text())['cases']
 roots={x['id']:x for x in base['cases']}; cm={x['id']:x for x in cases}; residual={json.loads(s)['id']:json.loads(s)['source_code'] for s in RES.read_text().splitlines()}
 catalog={}
 with CAT.open() as f:
  for row in csv.reader(f,delimiter='\t'):
   if len(row)>=5 and row[4] and row[4]!='name':catalog[row[4]]='|'.join((row[0].replace(' ',', ' ).replace(', ',',').replace(' ',',') ,row[1],row[2].replace(' ',',').replace(' ',', ' ).replace(', ',',').replace(' ',',') ))
 # normalize helper for exact tabular gc fields
 def ccat(row):return '|'.join((',' .join(row[0].split()),row[1],','.join(row[2].split())))
 catalog={}
 with CAT.open() as f:
  for row in csv.reader(f,delimiter='\t'):
   if len(row)>=5 and row[4] and row[4]!='name':catalog[row[4]]=ccat(row)
 records=[];errors=[]
 for ident,x in roots.items():
  src=parse(x['source_code']);tgt=parse(x['target_code']);r=cm[ident];ex=batch[ident]['extraction'];emb=ex['embedding']
  checks={}
  checks['cases36_exact_source_target']=r['source_code']==x['source_code'] and r['target_code']==x['target_code']
  checks['residual_source_exact']=parse(residual[ident])==src
  checks['catalog_source_exact']=catalog.get(ident)==x['source_code']
  checks['source_exterior_exact']=tuple(ex['exterior'])==src[2]
  p=dual_paths(*src); checks['dual_paths_recomputed']=emb['dual_paths']['tail_to_exterior']==p['tail_to_exterior'] and emb['dual_paths']['head_to_exterior']==p['head_to_exterior']
  ev=make_events(src[0],src[1],p)
  checks['events_recomputed']=emb['dual_paths']['through_arcs']==[a['arc'] for a in ev]
  n=len(src[1])
  # Verify the H word restricts exactly to the pinned original along the zero edge.
  edge=emb['edge_words']; sgout=list(emb['signs'])
  checks['H_zero_word_restricts_to_source']=[z for z in edge['zero'] if abs(z)<=n]==list(src[0])
  checks['H_crossing_signs_begin_with_source']=[*sgout[:n]]==list(src[1])
  faces,boundary=independent_h_boundary(edge,sgout,n,emb['tail_reversed'],emb['head_reversed'],emb['infinity_order_indices']); checks['H_embedding_genuszero_exterior']=faces==len(sgout)+4 and boundary==list(src[2]) and faces==emb['faces']
  gens,rels=relation_data(edge,sgout);gen_ids={g for vals in gens.values() for g in vals}; checks['relators_independently_rebuilt']=len(rels)==len(sgout)+3 and [len(w) for w in rels]==([4]*len(sgout)+[3,3,4]) and all(abs(tok) in gen_ids for w in rels for tok in w)
  # Compare to generated normalized input if it exists yet.
  inpath=S5/f'{ident}.txt';normalized=False
  if inpath.exists():
   ssource,meta,serialized=parse_serialized(inpath);normalized=(ssource==x['source_code'] and serialized==rels and meta[0]==len(gens and {g for v in gens.values() for g in v}) and meta[2]==len(rels));checks['s5_normalized_spec_matches_independent_relators']=normalized
  else:checks['s5_normalized_spec_matches_independent_relators']=None
  bad=[k for k,v in checks.items() if v is False]
  if bad:errors.append({'id':ident,'failed_checks':bad})
  records.append({'id':ident,'checks':checks,'source_code':x['source_code'],'source_exterior':list(src[2]),'recomputed_route':p,'edge_word_lengths':{k:len(v) for k,v in edge.items()},'presentation_generator_count':len({g for v in gens.values() for g in v}),'presentation_relator_count':len(rels),'normalized_spec_checked':inpath.exists()})
 out={'schema':'independent-hgraph36-source-exterior-presentation-audit-v1','case_count':len(records),'all36_error_count':len(errors),'inputs':{'root_input':str(BASE),'root_input_sha256':sha(BASE),'cases36':str(CASES),'cases36_sha256':sha(CASES),'s3_batch':str(BATCH),'s3_batch_sha256':sha(BATCH),'rotation_diagnostic':str(DIAG),'rotation_diagnostic_sha256':sha(DIAG),'residuals':str(RES),'residuals_sha256':sha(RES),'catalogue':str(CAT),'catalogue_sha256':sha(CAT)},'method':'Independently parse exact signed Gauss code and original exterior, verify source against residual snapshot and authoritative catalogue, reconstruct the dual routes using Diagram half-edge faces, verify that saved H zero edge restricts exactly to the pinned source visits, the saved crossing-sign prefix matches the source, reconstruct the H ribbon graph from saved edge words/signs/vertex rotation choices and independently validate genus zero plus the merged exterior boundary, and reconstruct Wirtinger plus three vertex relators from the saved directed words. It does not independently regenerate each auxiliary-crossing insertion from event data. Existing normalized S5 files are compared when present.','errors':errors,'records':records}
 p=OUT/'hgraph36_independent_audit.json';p.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({'cases':len(records),'errors':len(errors),'normalized_specs_checked':sum(r['normalized_spec_checked'] for r in records),'sha256':sha(p)},indent=2))
if __name__=='__main__':main()
