#!/usr/bin/env python3
"""Build versioned web datasets from an audited invariant export and catalogues."""
import argparse,csv,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--audit',type=Path,required=True);p.add_argument('--figures',type=Path,required=True);p.add_argument('--site',type=Path,required=True);a=p.parse_args()
audit=json.loads(a.audit.read_text());out=a.site/'data';out.mkdir(exist_ok=True)
manifest={'schemaVersion':1,'datasets':[]}
for space,folder,filename,maximum,keys in [('planar','plane','primes_5_crossings_plane.txt',5,[('loop_arrow','loop_arrow_polynomial','Loop arrow polynomial'),('dbc','dbc_jones','Double-branched-cover Jones polynomial')]),('spherical','sphere','primes_6_crossings_sphere_with_external_region.txt',6,[('arrow','arrow_polynomial','Arrow polynomial')])]:
 catalogue={r['name']:r for r in csv.DictReader((a.figures/folder/filename).open(),delimiter='\t')};records=[]
 for item in audit[space]['records']:
  cat=catalogue[item['id']]
  assert (cat['gc1'],cat['gc2'],cat['gc3'])==(item['gauss_code'],item['crossing_signs'],item['exterior_arcs'])
  join=item.get('invariant_join',{'basis':'Exact Gauss visits, crossing signs and exterior arcs in raw frontier','sourceRow':item.get('invariant_source_row')})
  inv={key:{'value':item[field],'source':('Raw planar invariant frontier, exact diagram match' if space=='planar' else 'Historical named spherical arrow table, ID and Gauss-code cross-check'),'match':join['basis']} for key,field,_ in keys}
  assert all(isinstance(v['value'],str) and v['value'].strip() for v in inv.values())
  knot=cat['is.knottype']=='TRUE';sphere=cat['is.knotoid.on.the.sphere']=='TRUE'
  note='Status is transcribed from the named catalogue. Matching invariant values do not establish equivalence.'
  if item['catalogue_status']=='candidate_prime':note+=' This entry retains its historical candidate label; later proof results have not been applied as a status overlay.'
  records.append({'id':item['id'],'space':space,'crossings':len(cat['gc2']),'status':item['catalogue_status'],'labelColor':'red' if knot else 'blue' if space=='planar' and sphere else 'black','diagram':f'assets/{space}/{item["id"]}.svg','gauss':{'visits':list(map(int,cat['gc1'].split())),'signs':cat['gc2'],'exterior':list(map(int,cat['gc3'].split()))},'invariants':inv,'provenance':{'catalogue':filename,'notes':note,'invariantJoin':join},'knotType':knot,'sphericalRepresentative':sphere})
 name=f'{space}-through-{maximum}'
 (out/(name+'.json')).write_text(json.dumps({'schemaVersion':1,'records':records},ensure_ascii=False,indent=2)+'\n')
 manifest['datasets'].append({'id':name,'space':space,'title':f'{space.title()} catalogue · through {maximum} crossings','path':name+'.json','coverage':{'maxCrossings':maximum,'meaning':'Named catalogue entries; trivial diagram is not listed'},'invariants':[{'key':k,'label':label} for k,_,label in keys]})
(out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
sources={k:{'file':Path(v['path']).name,'sha256':v['sha256']} for k,v in audit['sources'].items()}
(out/'provenance.json').write_text(json.dumps({'sources':sources,'methodNotes':audit['method_notes'],'catalogueReconciliation':audit['catalogue_reconciliation']},indent=2)+'\n')
print('Built',[(d['id']) for d in manifest['datasets']])

# Reapply accepted proof resolutions after regenerating historical catalogue data.
from apply_proof_overlay import apply as apply_proof_overlay
if (a.site / "data/resolved-pairs.json").exists():
 apply_proof_overlay(a.site)
