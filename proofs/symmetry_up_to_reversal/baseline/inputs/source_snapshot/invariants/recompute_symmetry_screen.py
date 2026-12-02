#!/usr/bin/env python3
"""Direct affine-coloring necessary-invariant screen for named knotoid tables.

Each of eight bit transforms is solved independently for q=3,5. Equal profile
vectors are reported UNKNOWN, never as evidence that a symmetry exists.
"""
import argparse, collections, hashlib, importlib.util, json, sys, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
SOLVER_DIR=HERE/'pinned_solver'
sys.path.insert(0,str(SOLVER_DIR))
import affine_orbit_audit as audit
DEFAULT_PLANAR=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
DEFAULT_SPHERE=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json')
BITS={1:'mirror',2:'projection_reflection',3:'rotation',4:'reversal',5:'reversal_mirror',6:'reversal_projection_reflection',7:'reversal_rotation'}

def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def transform(word,signs,exterior,n,bit):
 w=list(word); e=list(exterior); s=signs
 mirror=bool(bit&1); reflection=bool(bit&2); reversal=bool(bit&4)
 if reversal:
  w.reverse(); e=[2*n-x for x in e]
 if mirror: w=[-x for x in w]
 if mirror ^ reflection: s=''.join('+' if c=='-' else '-' for c in s)
 # Knoto-ID requires crossing labels to increase in first-appearance order.
 labels={}; remapped=[]; signs=['']*len(s)
 for x in w:
  old=abs(x)
  if old not in labels:
   labels[old]=len(labels)+1
   signs[labels[old]-1]=s[old-1]
  remapped.append((1 if x>0 else -1)*labels[old])
 if len(labels)!=len(s): raise ValueError('crossing/sign count mismatch after transform')
 return remapped,''.join(signs),sorted(e)

def profile(word,signs,ext,q,spherical):
 tuples=audit.solve_record(word,signs,ext,q)['tuples']
 counts=collections.Counter()
 for t,m in tuples:
  key=tuple(t[1:] if spherical else (t[0],t[1],t[3]))
  counts[key]+=m
 return tuple((list(k),v) for k,v in sorted(counts.items()))

def first_vector_mismatch(vectors,shift):
 for g in range(8):
  h=g^shift
  if vectors[g]!=vectors[h]:
   return {'g':g,'g_xor_shift':h,'profile_g':vectors[g],'profile_g_xor_shift':vectors[h]}
 return None

def process_record(rec,spherical):
 g=rec['gauss']; word=list(map(int,g['visits'])); signs=g['signs']; ext=list(map(int,g['exterior']))
 n=len(signs); transformed=[]
 for bit in range(8):
  w,s,e=transform(word,signs,ext,n,bit)
  # Solve every transform directly using the pinned independent solver.
  transformed.append({'bit':bit,'word':w,'signs':s,'exterior':e,
                      'q':{str(q):profile(w,s,e,q,spherical) for q in (3,5)}})
 operations={}
 for shift,name in BITS.items():
  per_q={}
  for q in (3,5):
   vectors=[x['q'][str(q)] for x in transformed]
   witness=first_vector_mismatch(vectors,shift)
   per_q[str(q)]={'status':'obstructed' if witness else 'unknown','witness':witness}
  operations[str(shift)]={'name':name,'per_q':per_q,
    'status':'obstructed' if any(x['status']=='obstructed' for x in per_q.values()) else 'unknown'}
 return {'id':rec['id'],'crossings':int(rec['crossings']),'published_status':rec.get('status'),
         'screen_status':'necessary_invariant_obstruction_or_unknown','operations':operations}

def counts_for(rows):
 out={}
 for r in rows:
  n=str(r['crossings']); out.setdefault(n,{})
  for bit,op in r['operations'].items():
   x=out[n].setdefault(bit,{'name':op['name'],'obstructed':0,'unknown':0,'q3_obstructed':0,'q5_obstructed':0})
   x[op['status']]+=1
   for q in ('3','5'):
    if op['per_q'][q]['status']=='obstructed': x[f'q{q}_obstructed']+=1
 return {n:{b:byop[b] for b in sorted(byop,key=int)} for n,byop in sorted(out.items(),key=lambda x:int(x[0]))}

def process_dataset(name,path,spherical):
 source=json.loads(path.read_text())
 records=source['records']
 if spherical:
  records=[r for r in records if r.get('status')=='prime']
 results=[]; start=time.monotonic()
 for i,r in enumerate(records,1):
  results.append(process_record(r,spherical))
  if i%25==0 or i==len(records):
   elapsed=time.monotonic()-start
   print(f'{name}: {i}/{len(records)} solved ({elapsed:.1f}s)',flush=True)
 return {'dataset':name,'source_path':str(path),'source_sha256':sha(path),'record_count':len(records),
         'records':results,'crossing_operation_summary':counts_for(results)}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--planar',type=Path,default=DEFAULT_PLANAR);ap.add_argument('--spherical',type=Path,default=DEFAULT_SPHERE);ap.add_argument('--out',type=Path,default=HERE/'results');args=ap.parse_args()
 args.out.mkdir(parents=True,exist_ok=True)
 manifest={'schema':'oriented-knotoid-symmetry-screen-v1','created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
  'interpretation':'Necessary-invariant screen only: a mismatch obstructs the operation if profiles are invariants for the category; equal profiles are UNKNOWN, never positive evidence.',
  'bit_mapping':{str(k):v for k,v in BITS.items()},
  'profile_definition':{'planar':'q3/q5 tuples (t[0], t[1], t[3]) with multiplicities, direct solve_record for each transformed diagram.',
   'spherical':'q3/q5 tuples (t[1], t[2], t[3], t[4]) with multiplicities; the designated exterior coordinate t[0] is summed out.',
   'comparison':'For operation shift s, compare the ordered 8-vector V[g] with V[g XOR s] at every g=0..7, separately for q=3 and q=5.'},
  'solver':{'algorithm_source_original':'/Users/dimos/Documents/GitHub/knotoid_classification_code/tmp/independent_equivalence/affine_orbit_audit.py','original_sha256':'fa8c2c1a6ed920628ff7c5ed0e42aa072fdd03a7c1219598bc4f1a0bf9942183',
    'pinned_solver_sha256':sha(SOLVER_DIR/'affine_orbit_audit.py'),'pinned_rotation_system_sha256':sha(SOLVER_DIR/'conversion_audit.py')},
  'command':f'python3 {Path(__file__).resolve()} --planar {args.planar} --spherical {args.spherical} --out {args.out}',
  'datasets':[]}
 for name,path,sph in [('planar',args.planar,False),('spherical',args.spherical,True)]:
  d=process_dataset(name,path,sph)
  target=args.out/f'{name}_per_diagram.jsonl'
  with target.open('w') as f:
   for r in d.pop('records'): f.write(json.dumps(r,separators=(',',':'))+'\n')
  d['per_diagram_path']=str(target);d['per_diagram_sha256']=sha(target)
  manifest['datasets'].append(d)
 manifest_path=args.out/'summary.json';manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')
 print(json.dumps({'summary':str(manifest_path),'summary_sha256':sha(manifest_path),
  'dataset_counts':[(x['dataset'],x['record_count']) for x in manifest['datasets']]},indent=2))
if __name__=='__main__':main()
