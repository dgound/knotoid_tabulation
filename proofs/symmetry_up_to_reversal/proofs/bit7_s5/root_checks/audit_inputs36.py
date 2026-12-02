#!/usr/bin/env python3
"""Independent read-only source / reverse-rotation / exterior-face audit for the 36 pinned inputs."""
import json, hashlib, csv
from pathlib import Path
from collections import Counter
from tools.knotoid_plot.model import Diagram
W=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694')
U=W/'symmetry_recomputation_20261201/up_to_reversal'
OUT=U/'planar_exterior_s5_20261201/root_checks'
BASE=U/'saved_representatives_remaining36/root_input_verification.json'
CASES=U/'planar_exterior_s5_20261201/cases36.json'
CAT=Path('/Users/dimos/Documents/GitHub/knotoid_classification_code/output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parse(s):
 v,sg,e=s.split('|'); return tuple(map(int,v.split(','))),sg,tuple(sorted(map(int,e.split(','))))
def fmt(v,s,e):return ','.join(map(str,v))+'|'+s+'|'+','.join(map(str,e))
def revrot(v,sg,e):
 n=len(sg); out=[]; mapping={}; signs=[]
 for x in reversed(v):
  x=-x; a=abs(x)
  if a not in mapping:
   mapping[a]=len(mapping)+1; signs.append(sg[a-1])
  out.append((1 if x>0 else -1)*mapping[a])
 return tuple(out),''.join(signs),tuple(sorted(2*n-x for x in e))
def diagram_audit(v,sg,e):
 d=Diagram(v,tuple(1 if x=='+' else -1 for x in sg),e);d.check_planar(); ix=d.exterior_index
 face=d.faces[ix]; got=tuple(sorted({a for a,_ in face}))
 return {'faces':len(d.faces),'euler_characteristic':d.euler_characteristic,'exterior_face_index':ix,'exterior_boundary_arcs':list(got),'unique_face_match':sum({a for a,_ in f}==set(e) for f in d.faces)==1}

def main():
 b=json.loads(BASE.read_text()); cd=json.loads(CASES.read_text()); assert len(b['cases'])==36 and len(cd['cases'])==36
 assert sha(BASE)==json.loads((U/'planar_exterior_s5_20261201/root_task_manifest.json').read_text())['input36_sha256']
 byid={x['id']:x for x in b['cases']}; cby={x['id']:x for x in cd['cases']}
 # Authoritative file is TSV: gc1 visits, gc2 signs, gc3 exterior, status, name, ...
 catalog={}
 with CAT.open() as f:
  for row in csv.reader(f,delimiter='\t'):
   if len(row)>=5 and row[4] and row[4]!='name':
    catalog[row[4]]=('|'.join((row[0].replace(' ',',') ,row[1],row[2].replace(' ',',') )))
 rows=[]; errs=[]
 for id,x in byid.items():
  raw=x['source_code']; target=x['target_code']; src=parse(raw);tgt=parse(target); rc=cby[id]
  got=fmt(*src); calc=fmt(*revrot(*src)); catraw=catalog.get(id)
  try: sa=diagram_audit(*src);ta=diagram_audit(*tgt)
  except Exception as ex: sa=ta={'error':repr(ex)}
  checks={'case_manifest_source_equal_input':rc['source_code']==raw,'case_manifest_target_equal_input':rc['target_code']==target,
   'source_catalogue_exact':catraw==raw,
   'independent_revrot_equals_target':calc==target,'source_ext_maps_to_target_ext':list(revrot(*src)[2])==list(tgt[2]),
   'source_exterior_face_valid':sa.get('unique_face_match',False),'target_exterior_face_valid':ta.get('unique_face_match',False),
   'source_spherical_face_count_n_plus1':sa.get('faces')==len(src[1])+1,'target_spherical_face_count_n_plus1':ta.get('faces')==len(tgt[1])+1}
  if not all(checks.values()):errs.append({'id':id,'checks':checks,'catalogue_code':catraw,'expected_catalogue_code':raw})
  rows.append({'id':id,'source_code':raw,'target_code':target,'recomputed_reverse_rotation':calc,'source_exterior':list(src[2]),'mapped_target_exterior':list(revrot(*src)[2]),'target_exterior':list(tgt[2]),'source_diagram':sa,'target_diagram':ta,'checks':checks})
 result={'schema':'independent-input-binding-and-exterior-face-audit-v1','scope':'36 pinned residual source/bit7 pairs; independent catalog/input binding, reverse-rotation, planar rotation-system/exterior validation','input_path':str(BASE),'input_sha256':sha(BASE),'cases36_path':str(CASES),'cases36_sha256':sha(CASES),'catalogue_path':str(CAT),'catalogue_sha256':sha(CAT),'converter':'tools.knotoid_plot.model.Diagram (rotation system, Euler check, unique exterior_index)','checks_passed':len(rows)-len(errs),'case_count':len(rows),'error_count':len(errs),'errors':errs,'records':rows}
 out=OUT/'inputs36_independent_audit.json';out.write_text(json.dumps(result,indent=2)+'\n')
 print(json.dumps({'cases':len(rows),'errors':len(errs),'sha256':sha(out)},indent=2))
if __name__=='__main__':main()
