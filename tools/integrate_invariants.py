"""Attach exact per-diagram calculations without altering partition descriptors."""
import argparse,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--site',type=Path,required=True);p.add_argument('--results',type=Path,required=True);a=p.parse_args()
batch=json.loads(a.results.read_text()); lookup={(r['space'],r['id']):r for r in batch['records']}
def poly(coeffs,var):
 out=[]
 for power,c in sorted(((int(k),int(v)) for k,v in coeffs.items())):
  if not c:continue
  term=('' if abs(c)==1 and power else str(abs(c)))
  if power:term+=('*' if term else '')+var+(f'^({power})' if power!=1 else '')
  out.append((' - ' if c<0 else (' + ' if out else ''))+term)
 return ''.join(out).strip() or '0'
def item(label,value,description='',tex=None,**kw):
 d={'label':label,'value':value,'description':description,'source':'Additional catalogue calculation; data/additional-invariants-provenance.json',**kw}
 if tex is not None:d['tex']=tex
 return d
for descriptor in json.loads((a.site/'data/manifest.json').read_text())['datasets']:
 path=a.site/'data'/descriptor['path']; obj=json.loads(path.read_text())
 for r in obj['records']:
  b=lookup[(r['space'],r['id'])]; code=json.dumps({'word':r['gauss']['visits'],'signs':r['gauss']['signs']},sort_keys=True,separators=(',',':')); assert hashlib.sha256(code.encode()).hexdigest()==b['word_signs_sha256']; assert r['space']!='planar' or r['gauss']['exterior']==b['planar_affine']['exterior']; inv=r['invariants']; s=b['spherical']; height=s['index_and_height']
  for name,q in [('W1',3),('W2',5)]:
   label=f'{name} shadow coloring signature (mod {q})'
   if r['space']=='planar':
    tuples=b['planar_affine']['signatures'][name]['tuple_multiset']
    value='; '.join('('+','.join(map(str,t))+') × '+str(n) for t,n in tuples) or 'Empty multiset'
    tex=r'\varnothing' if not tuples else r'\left\{'+r',\;'.join(r'('+','.join(map(str,t))+r')^{\times '+str(n)+'}' for t,n in tuples)+r'\right\}'
    inv[name.lower()]=item(label,value,'Tuple order: exterior region, tail region, first arc, head region, last arc. Superscript × gives multiplicity.',tex,tuples=tuples,field=q)
   else:inv[name.lower()]=item(label,None,'Depends on a designated planar exterior region.',status='not_applicable')
  inv['index']=item('Index polynomial',poly(height['index_polynomial'],'t'),'Spherical invariant of the displayed orientation.')
  for key,coeff in zip(('over_closure','under_closure'),s['ordered_closures']):
   inv[key]=item(('Overpass' if key=='over_closure' else 'Underpass')+' closure polynomial',poly(coeff,'A'),'Writhe-normalized bracket; the unknot has value 1. The over/under order is retained.')
  for key,sym in [('h_plus','+'),('h_minus','-')]:
   h=s['height_bounds'][key];v=h['certified_value']
   tex=f'h_{{{sym}}}={v}' if v is not None else f"{h['lower_bound']}\\le h_{{{sym}}}\\le {h['shortcut_upper_bound']}"
   inv[key]=item('Positive signed height' if sym=='+' else 'Negative signed height',str(v) if v is not None else f"[{h['lower_bound']}, {h['shortcut_upper_bound']}]",'Exact: the index bound is attained by an explicit shortcut.' if v is not None else 'Bounds only; exact height not certified by this calculation.',tex,certified=v is not None,**h)
  seq=height['unique_minimal_sequence']
  inv['minimal_sign_sequence']=item('Minimal shortcut sign sequence',None if seq is None else '('+','.join('+' if x>0 else '-' for x in seq)+')','Ordered along the knotoid; certified only when both index bounds are attained together.' if seq is not None else 'Not certified by this calculation.',None if seq is None else (r'\varnothing' if not seq else '('+','.join('+' if x>0 else '-' for x in seq)+')'),status='not_certified' if seq is None else 'complete')
  groups=batch['group_counts'][b['word_signs_sha256']]
  for group in ('S5','S6'):
   count=groups['counts'][group];assert count['status']=='complete'
   restriction='Tail subgroup cyclic of order 4, all incident meridians nonidentity; head subgroup order 20.' if group=='S5' else 'Zero/plus meridian cycle types (3,1,1,1)/(3,2,1); tail/head subgroup orders 18/24.'
   inv[group.lower()]=item(f'Restricted {group} homomorphism count',str(count['raw_count']),restriction,normalizedCount=count['normalized_count'])
   if 'reversal_counts' in groups:
    rev=groups['reversal_counts'][group];assert rev['status']=='complete'
    inv[group.lower()+'_reverse']=item(f'Restricted {group} count of the reversal',str(rev['raw_count']),'Same restriction, with the diagram orientation reversed.',normalizedCount=rev['normalized_count'])
  r['provenance']['additionalInvariants']='Computed for this exact signed Gauss code; affine signatures also retain its exterior. Oriented values are not symmetry-orbit signatures.'
 path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
meta={k:v for k,v in batch.items() if k not in ('records','group_counts')}
meta['resultsSha256']=hashlib.sha256(a.results.read_bytes()).hexdigest()
meta['scope']='Exact displayed orientation; reversal counts explicitly labelled. No classification statuses changed. Planar affine signatures are inapplicable to spherical records without an exterior choice. Height intervals are bounds, not exact invariants.'
(a.site/'data/additional-invariants-provenance.json').write_text(json.dumps(meta,indent=2)+'\n')
print('Integrated',len(lookup),'records')
