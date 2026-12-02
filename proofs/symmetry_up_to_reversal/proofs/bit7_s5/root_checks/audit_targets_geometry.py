#!/usr/bin/env python3
"""Re-extract all target H diagrams and independently check source binding, genus and exterior."""
import json,time,hashlib,sys
from pathlib import Path
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694');U=W/'symmetry_recomputation_20261201/up_to_reversal'
BASE=U/'saved_representatives_remaining36/root_input_verification.json';OUT=U/'planar_exterior_s5_20261201/root_checks';STRUCT=U/'resolution_37/structure'
sys.path.insert(0,str(STRUCT));sys.path.insert(0,str(OUT));import hgraph_s3_batch as builder;import audit_hgraph36 as audit

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
rows=[]; errs=[]
for i,c in enumerate(json.loads(BASE.read_text())['cases'],1):
 raw=c['target_code'];v,s,e=raw.split('|'); code=' '.join(v.split(','))+'|'+s+'|'+' '.join(e.split(','))
 ext=builder.find_embeddings('TARGET_'+c['id'],code,time.monotonic()+30)
 checks={'unique_target_embedding':ext.get('status')=='unique_embedding'}
 rec={'id':c['id'],'target_code':raw,'extraction_status':ext.get('status')}
 if ext.get('status')=='unique_embedding':
  emb=ext['embedding']; vv,ss,ee=audit.parse(raw);n=len(ss);edge=emb['edge_words'];signs=list(emb['signs'])
  faces,boundary=audit.independent_h_boundary(edge,signs,n,emb['tail_reversed'],emb['head_reversed'],emb['infinity_order_indices'])
  checks.update({'zero_word_restricts_exactly_to_target': [x for x in edge['zero'] if abs(x)<=n]==list(vv),'sign_prefix_matches_exact_target':signs[:n]==list(ss),'genus_zero':faces==len(signs)+4,'face_count_matches_extraction':faces==emb['faces'],'merged_outer_boundary_matches_target_exterior':boundary==list(ee)})
  rec.update({'faces':faces,'crossings':len(signs),'source_exterior':list(ee),'recomputed_merged_outer_boundary':boundary,'edge_word_lengths':{k:len(w) for k,w in edge.items()}})
 if not all(checks.values()):errs.append({'id':c['id'],'checks':checks})
 rec['checks']=checks;rows.append(rec)
report={'schema':'independent-target-hgraph-geometry-audit-v1','case_count':len(rows),'error_count':len(errs),'root_input':str(BASE),'root_input_sha256':sha(BASE),'method':'Target is the exact pinned bit-7 Gauss code with its transformed exterior set. Reviewed H converter re-extracts the candidate; an independent half-edge rotation/DSU implementation checks zero-edge source recovery, crossing-sign prefix, Euler genus-zero face count, and the merged exterior boundary.','errors':errs,'cases':rows}
p=OUT/'target_geometry_audit.json';p.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'cases':len(rows),'errors':len(errs),'sha256':sha(p)},indent=2))
