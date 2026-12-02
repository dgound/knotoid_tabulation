#!/usr/bin/env python3
"""Linear Alexander-shadow family screens for plane/sphere symmetry candidates.

Exact profile images are represented by an affine point, canonical RREF basis,
and projection-fiber exponent; no full nullspace enumeration is used in the run.
"""
import argparse, collections, hashlib, itertools, json, sys, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'pinned_solver'))
import affine_orbit_audit as audit
import recompute_symmetry_screen as sym
DEFAULT_PLANAR=sym.DEFAULT_PLANAR; DEFAULT_SPHERE=sym.DEFAULT_SPHERE
PARAMS={3:[1,2],5:[1,2,3,4],7:[1,2,3,4,5,6],11:list(range(1,11))}
SHIFTS={1:'mirror',3:'rotation'}

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def mod_rref(rows,width,p):
 a=[[x%p for x in row] for row in rows]
 pivots=[]; r=0
 for c in range(width):
  k=next((k for k in range(r,len(a)) if a[k][c]%p),None)
  if k is None:continue
  a[r],a[k]=a[k],a[r]
  inv=pow(a[r][c],-1,p);a[r]=[(x*inv)%p for x in a[r]]
  for i in range(len(a)):
   if i!=r and a[i][c]%p:
    z=a[i][c]%p;a[i]=[(x-z*y)%p for x,y in zip(a[i],a[r])]
  pivots.append(c);r+=1
  if r==len(a):break
 return [row for row in a[:r]],pivots

def solve_affine(equations,n,p):
 rows,basis_pivots=mod_rref(equations,n+1,p)
 for row in rows:
  if not any(x%p for x in row[:n]) and row[n]%p:return None
 # Find pivots from RREF rows; augmented last column is not a pivot after consistency.
 pivots=[]
 for row in rows:
  pivot=next((j for j,x in enumerate(row[:n]) if x%p),None)
  if pivot is not None:pivots.append(pivot)
 free=[j for j in range(n) if j not in pivots]
 point=[0]*n
 for row,j in zip([r for r in rows if any(x%p for x in r[:n])],pivots):point[j]=row[n]%p
 basis=[]
 nonzero_rows=[r for r in rows if any(x%p for x in r[:n])]
 for f in free:
  v=[0]*n;v[f]=1
  for row,j in zip(nonzero_rows,pivots):v[j]=(-row[f])%p
  basis.append(v)
 return point,basis

def geometry(word,signs,exterior):
 _,faces=audit.rotation_faces(word,signs)
 n_cross=len(signs);arcs=2*n_cross+1
 face_of={d:i for i,f in enumerate(faces) for d in f}
 ext=next(i for i,f in enumerate(faces) if {a for a,_ in f}==set(exterior))
 return faces,face_of,ext,arcs

def equations(word,signs,exterior,p,s,spherical):
 faces,face_of,ext,arcs=geometry(word,signs,exterior);nvar=arcs+len(faces);eq=[]
 def add(terms,rhs=0):
  row=[0]*(nvar+1)
  for j,c in terms:row[j]=(row[j]+c)%p
  row[nvar]=rhs%p;eq.append(row)
 inv=pow(s,-1,p);pos_coef=(1+inv)%p;neg_coef=(s+1)%p
 for c,sgn in enumerate(signs,1):
  x=word.index(-c);y=word.index(c)
  bcoef=pos_coef if sgn=='+' else neg_coef
  ocoef=inv if sgn=='+' else s
  add([(x+1,1),(x,1),(y,-bcoef)])
  add([(y+1,1),(y,-ocoef)])
 for a in range(arcs):add([(arcs+face_of[a,0],1),(arcs+face_of[a,1],1),(a,-1)])
 proj=([arcs+face_of[0,0],0,arcs+face_of[arcs-1,1],arcs-1] if spherical
       else [arcs+ext,arcs+face_of[0,0],arcs+face_of[arcs-1,1]])
 return eq,nvar,proj

def canonical_profile(word,signs,exterior,p,s,spherical):
 eq,nvar,proj=equations(word,signs,exterior,p,s,spherical)
 sol=solve_affine(eq,nvar,p)
 if sol is None:return {'empty':True,'profile_dimension':None,'fiber_dimension':None}
 point,basis=sol;projected_point=[point[j] for j in proj]
 projected_basis=[[v[j] for j in proj] for v in basis]
 rref,pivots=mod_rref(projected_basis,len(proj),p)
 def reduce(v):
  z=[x%p for x in v]
  for row,pivot in zip(rref,pivots):
   coeff=z[pivot]
   if coeff:z=[(x-coeff*y)%p for x,y in zip(z,row)]
  return tuple(z)
 offset=reduce(projected_point)
 return {'empty':False,'offset':list(offset),'basis':[list(r) for r in rref],
   'basis_pivots':pivots,'profile_dimension':len(rref),
   'fiber_dimension':len(basis)-len(rref),'ambient_dimension':len(proj)}

def vec_sub(a,b,p):return tuple((x-y)%p for x,y in zip(a,b))
def vec_add(a,b,p):return tuple((x+y)%p for x,y in zip(a,b))
def vec_reduce(v,basis,p):
 v=list(v);rr,pivots=mod_rref(basis,len(v),p)
 for row,pivot in zip(rr,pivots):
  z=v[pivot]%p
  if z:v=[(x-z*y)%p for x,y in zip(v,row)]
 return tuple(v)
def in_span(v,basis,p):return all(x%p==0 for x in vec_reduce(v,basis,p))
def in_affine(v,profile,p):
 if profile.get('empty'):return False
 return in_span(vec_sub(v,profile['offset'],p),profile['basis'],p)

def profile_count(v,profile,p):
 if not in_affine(v,profile,p):return 0
 return p**profile['fiber_dimension']

def mismatch_witness(a,b,p):
 if a.get('empty') or b.get('empty'):
  if a.get('empty') and b.get('empty'):return None
  present=b if a.get('empty') else a
  return {'tuple':present['offset'],'count_a':profile_count(present['offset'],a,p),'count_b':profile_count(present['offset'],b,p)}
 basea=tuple(a['offset']);baseb=tuple(b['offset'])
 if not in_affine(basea,b,p):
  return {'tuple':list(basea),'count_a':profile_count(basea,a,p),'count_b':0}
 if not in_affine(baseb,a,p):
  return {'tuple':list(baseb),'count_a':0,'count_b':profile_count(baseb,b,p)}
 # Same affine coset. Different subspaces imply a direction present in one only.
 for v in a['basis']:
  if not in_span(v,b['basis'],p):
   point=vec_add(basea,v,p);return {'tuple':list(point),'count_a':profile_count(point,a,p),'count_b':0}
 for v in b['basis']:
  if not in_span(v,a['basis'],p):
   point=vec_add(basea,v,p);return {'tuple':list(point),'count_a':0,'count_b':profile_count(point,b,p)}
 if a['fiber_dimension']!=b['fiber_dimension']:
  return {'tuple':list(basea),'count_a':p**a['fiber_dimension'],'count_b':p**b['fiber_dimension']}
 return None

def direct_profile(word,signs,exterior,p,s,spherical):
 eq,nvar,proj=equations(word,signs,exterior,p,s,spherical);sol=solve_affine(eq,nvar,p)
 if sol is None:return {}
 point,basis=sol;counts=collections.Counter()
 for coeffs in itertools.product(range(p),repeat=len(basis)):
  x=[(point[i]+sum(c*v[i] for c,v in zip(coeffs,basis)))%p for i in range(nvar)]
  key=tuple(x[j] for j in proj)
  counts[key]+=1
 return dict(counts)

def expand_profile(profile,p):
 if profile.get('empty'):return {}
 base=profile['offset'];basis=profile['basis'];out=collections.Counter()
 for coeffs in itertools.product(range(p),repeat=len(basis)):
  v=tuple((base[i]+sum(c*b[i] for c,b in zip(coeffs,basis)))%p for i in range(len(base)))
  out[v]+=p**profile['fiber_dimension']
 return dict(out)

def run_record(rec,spherical,params):
 g=rec['gauss'];n=int(rec['crossings']);words=[]
 for bit in range(8):words.append(sym.transform(g['visits'],g['signs'],g['exterior'],n,bit))
 out={'id':rec['id'],'crossings':n,'status':rec.get('status'),'parameters':{}}
 for p,s in params:
  profs=[]
  for w,sg,e in words:profs.append(canonical_profile(w,sg,e,p,s,spherical))
  tests={}
  for shift,name in SHIFTS.items():
   perq={};first=None
   for i in range(8):
    j=i^shift
    witness=mismatch_witness(profs[i],profs[j],p)
    if witness:
     perq[str(i)]={'g':i,'g_xor_shift':j,**witness}
     if first is None:first=perq[str(i)]
   tests[str(shift)]={'name':name,'status':'obstructed' if first else 'unknown','witness':first,
      'mismatch_indices':sorted(map(int,perq))}
  out['parameters'][f'F{p}_s{s}']=tests
  if p==5 and s==3:
   for bit,(w,sg,e) in enumerate(words):
    old=audit.solve_record(w,sg,e,p)['tuples'];counts=collections.Counter()
    for t,m in old:counts[tuple(t[1:] if spherical else (t[0],t[1],t[3]))]+=m
    assert dict(counts)==expand_profile(profs[bit],p),(rec['id'],spherical,bit,dict(counts),expand_profile(profs[bit],p))
 return out

def direct_small_field_check(planar_path,sphere_path):
 cases=[]; max_dim=0
 for name,path,spherical in [('planar',planar_path,False),('spherical',sphere_path,True)]:
  rows=json.loads(path.read_text())['records']
  rows=[r for r in rows if not spherical or r.get('status')=='prime']
  sample=[r for r in rows if int(r['crossings'])<=3][:8]
  for rec in sample:
   g=rec['gauss'];n=int(rec['crossings'])
   words=[sym.transform(g['visits'],g['signs'],g['exterior'],n,b) for b in range(8)]
   for p,s in [(p,s) for p,ss in PARAMS.items() for s in ss]:
    for bit,(w,sg,e) in enumerate(words):
     eq,nvar,proj=equations(w,sg,e,p,s,spherical);sol=solve_affine(eq,nvar,p)
     dim=len(sol[1]) if sol else 0;max_dim=max(max_dim,dim)
     if dim>5:raise RuntimeError(f'direct check dimension cap exceeded: {name} {rec["id"]} p{p} s{s} bit{bit} dim{dim}')
     got=direct_profile(w,sg,e,p,s,spherical)
     fast=expand_profile(canonical_profile(w,sg,e,p,s,spherical),p)
     if got!=fast:raise AssertionError((name,rec['id'],p,s,bit,got,fast))
     cases.append({'dataset':name,'id':rec['id'],'p':p,'s':s,'bit':bit,'solution_dimension':dim,'projected_tuple_count':len(got)})
 return {'checked_case_count':len(cases),'max_full_solution_dimension':max_dim,'cases':cases}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--planar',type=Path,default=DEFAULT_PLANAR);ap.add_argument('--spherical',type=Path,default=DEFAULT_SPHERE);ap.add_argument('--out',type=Path,default=HERE/'results'/'alexander_family');args=ap.parse_args()
 args.out.mkdir(parents=True,exist_ok=True);params=[(p,s) for p,ss in PARAMS.items() for s in ss]
 summary={'schema':'alexander-shadow-family-screen-v1','family_definition':{'field_primes':{str(p):svals for p,svals in PARAMS.items()},
  'crossing_positive':{'under_out':'-under_in+(1+s^-1)*over_in','over_out':'s^-1*over_in'},
  'crossing_negative':{'under_out':'-under_in+(s+1)*over_in','over_out':'s*over_in'},
  'region_relation':'left_face+right_face=arc_color','profile':'planar exterior/tail-region/first-arc/head-region/last-arc; sphere tail-region/first-arc/head-region/last-arc, exterior summed out',
  'method':'modular Gaussian elimination; projected affine profile represented by canonical offset modulo projected-kernel RREF basis and fiber exponent dim(kernel)-rank(projected kernel); no full solution enumeration in main screen.'},
  'interpretation':'Mismatches are necessary-invariant obstructions only. Equal affine profiles are UNKNOWN, never positive evidence.',
  'cross_checks':{'p5_s3_matches_existing_W2':'asserted for every transformed source record by run_record','small_field_direct_exhaustive':direct_small_field_check(args.planar,args.spherical)},
  'sources':{'planar_path':str(args.planar),'planar_sha256':sha(args.planar),'spherical_path':str(args.spherical),'spherical_sha256':sha(args.spherical),
   'solver_source_original':str(HERE/'pinned_solver'/'affine_orbit_audit.py'),'solver_sha256':sha(HERE/'pinned_solver'/'affine_orbit_audit.py'),
   'transforms_script':str(HERE/'recompute_symmetry_screen.py'),'transforms_sha256':sha(HERE/'recompute_symmetry_screen.py')},'datasets':[]}
 for name,path,spherical in [('planar',args.planar,False),('spherical',args.spherical,True)]:
  records=json.loads(path.read_text())['records']
  if spherical:records=[r for r in records if r.get('status')=='prime']
  fpath=args.out/f'{name}_per_diagram.jsonl';start=time.monotonic();cross={}
  with fpath.open('w') as f:
   for i,rec in enumerate(records,1):
    result=run_record(rec,spherical,params)
    f.write(json.dumps(result,separators=(',',':'))+'\n')
    for key,tests in result['parameters'].items():
     pkey=key
     for shift,test in tests.items():
      x=cross.setdefault(pkey,{}).setdefault(shift,{'name':test['name'],'obstructed':0,'unknown':0})
      x[test['status']]+=1
    if i%25==0 or i==len(records): print(f'{name} Alexander family: {i}/{len(records)} ({time.monotonic()-start:.1f}s)',flush=True)
  summary['datasets'].append({'name':name,'count':len(records),'per_diagram_path':str(fpath),'per_diagram_sha256':sha(fpath),
   'runtime_seconds':round(time.monotonic()-start,2),'crossing_summaries_by_parameter':cross})
 sp=args.out/'summary.json';sp.write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({'summary':str(sp),'sha256':sha(sp)},indent=2))
if __name__=='__main__':main()
