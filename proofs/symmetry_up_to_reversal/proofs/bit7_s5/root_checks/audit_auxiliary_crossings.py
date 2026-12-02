#!/usr/bin/env python3
"""Audit all source/bit7 H embeddings against route-derived auxiliary crossing events."""
import json,time,hashlib,sys
from pathlib import Path
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694');U=W/'symmetry_recomputation_20261201/up_to_reversal'
BASE=U/'saved_representatives_remaining36/root_input_verification.json';STRUCT=U/'resolution_37/structure';OUT=U/'planar_exterior_s5_20261201/root_checks'
sys.path.insert(0,str(STRUCT));sys.path.insert(0,str(OUT));import hgraph_s3_batch as builder;import audit_hgraph36 as audit

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def format_code(raw):
 v,s,e=raw.split('|');return ' '.join(v.split(','))+'|'+s+'|'+' '.join(e.split(','))
def check(id,side,raw,emb):
 v,sg,e=audit.parse(raw);n=len(sg);paths=audit.dual_paths(v,sg,e);events=audit.make_events(v,sg,paths);orders=emb['order_choices'];edge=emb['edge_words'];signs=list(emb['signs']);errors=[]
 # Diagram half-edge convention is opposite the converter's signed delta convention; map delta_H=-delta_Diagram.
 blocks_by_arc={};plus_t=[];plus_h=[];minus_t=[];minus_h=[];expected_signs=list(sg)
 for ev in events:
  j,a,delta_d=ev['event'],ev['arc'],ev['delta'];delta=-delta_d;u=n+2*j+1;l=u+1
  block=[-u,l] if delta==1 else [l,-u]
  blocks_by_arc.setdefault(a,[]).append((j,block))
  if ev['branch']=='tail':plus_t.append(u);minus_t.append(-l)
  else:plus_h.append(u);minus_h.append(-l)
  expected_signs.extend(('-','+') if delta==1 else ('+','-'))
  if signs[u-1]!=('-' if delta==1 else '+') or signs[l-1]!=('+' if delta==1 else '-'):errors.append({'kind':'aux_crossing_sign','event':j,'delta_H':delta,'crossing_labels':[u,l],'actual':[signs[u-1],signs[l-1]]})
 # Rebuild the complete zero edge by arc blocks and saved lane order.
 zero=[];lane_records=[]
 for a in range(len(v)+1):
  items=blocks_by_arc.get(a,[]);fallback=[j for j,_ in items];order=orders.get(str(a),fallback)
  if sorted(order)!=sorted(fallback):errors.append({'kind':'lane_order_not_event_bijection','arc':a,'expected_event_ids':fallback,'saved_order':order})
  lane_records.append({'arc':a,'events':fallback,'saved_order':order})
  for j in order:
   block=next((b for jj,b in items if jj==j),None)
   if block is None:errors.append({'kind':'missing_event_block','arc':a,'event':j})
   else:zero.extend(block)
  if a<len(v):zero.append(v[a])
 if zero!=edge['zero']:
  errors.append({'kind':'zero_edge_aux_placement','expected':zero,'actual':edge['zero']})
 # The directed auxiliary branches follow tail route and reversed head route.
 expected={'plus_tail':plus_t,'plus_head':plus_h,'minus_tail':minus_t,'minus_head':minus_h}
 for name,w in expected.items():
  if edge[name]!=w:errors.append({'kind':'aux_edge_branch_order','edge':name,'expected':w,'actual':edge[name]})
 if signs!=expected_signs:errors.append({'kind':'complete_crossing_sign_order','expected':''.join(expected_signs),'actual':''.join(signs)})
 return {'id':id,'side':side,'target_or_source_code':raw,'route_paths':paths,'route_events':events,'converter_delta_rule':'delta_H = -delta_Diagram; upper sign = -delta_H, lower sign = delta_H','event_count':len(events),'lane_order_by_zero_arc':lane_records,'checked_aux_edges':expected,'error_count':len(errors),'errors':errors}

def main():
 rows=[];errors=[];batch=json.load(open(STRUCT/'hgraph_s3_batch.json'))['cases']
 for i,c in enumerate(json.load(open(BASE))['cases'],1):
  source=batch[c['id']]['extraction']['embedding'];rows.append(check(c['id'],'source',c['source_code'],source))
  raw=c['target_code'];ext=builder.find_embeddings('TARGET_'+c['id'],format_code(raw),time.monotonic()+30)
  if ext.get('status')!='unique_embedding':
   rows.append({'id':c['id'],'side':'target','status':ext.get('status'),'error_count':1,'errors':[{'kind':'nonunique-or-failed-target-extraction'}]})
  else: rows.append(check(c['id'],'target',raw,ext['embedding']))
 errors=[{'id':r['id'],'side':r['side'],'errors':r.get('errors')} for r in rows if r.get('error_count',0)]
 report={'schema':'independent-hgraph-auxiliary-event-audit-v1','case_count':36,'embedding_count':len(rows),'error_count':len(errors),'root_input':str(BASE),'root_input_sha256':sha(BASE),'method':'For each pinned source and bit7 target, independently compute dual paths from rotation-system faces, derive ordered route crossing events, map the face-side sign convention to the audited H converter, then check each event’s labeled upper/lower crossings, crossing signs, branch assignments, complete zero-edge insertion blocks at each lane order, and target/source crossing-sign word. The standard-rail isotopy argument remains the stated reason lane reorderings represent the same underlying route class; genus/exterior checks are separately recorded.','errors':errors,'records':rows}
 p=OUT/'auxiliary_crossing_event_audit.json';p.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'embeddings':len(rows),'errors':len(errors),'sha256':sha(p)},indent=2))
if __name__=='__main__':main()
