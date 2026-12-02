#!/usr/bin/env python3
"""Independent constant Alexander-shadow family (W1) necessary screen."""
import argparse,collections,hashlib,json,itertools,time
from pathlib import Path
import recompute_alexander_family as lin
import recompute_symmetry_screen as sym
HERE=Path(__file__).resolve().parent
PARAMS=[3,5,7,11,13]
SHIFTS={1:'mirror',3:'rotation'}
MOVE_AUDIT=Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/spherical_reproduction_20261130/move_audit/sphere-move-audit.tsv')
PLANAR_FIXTURE={'source':([-1,1],'-',[0,1,2]),'target':([], '',[0]),'move':'planar R1 from gauss_rules_cli fixture'}
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def equations(word,signs,exterior,p,spherical):
 faces,face_of,ext,arcs=lin.geometry(word,signs,exterior);nvar=arcs+len(faces);eq=[]
 def add(terms,rhs=0):
  row=[0]*(nvar+1)
  for j,c in terms:row[j]=(row[j]+c)%p
  row[nvar]=rhs%p;eq.append(row)
 for c,sgn in enumerate(signs,1):
  x=word.index(-c);y=word.index(c)
  if sgn=='+':
   add([(x+1,1),(x,-1)],1)
   add([(y+1,1),(x,-2),(y,1)],1)
  else:
   add([(x+1,1),(x,-1)],-1)
   add([(y+1,1),(x,-2),(y,1)],-1)
 for a in range(arcs):add([(arcs+face_of[a,0],1),(arcs+face_of[a,1],1),(a,-1)])
 proj=[arcs+ext,arcs+face_of[0,0],arcs+face_of[arcs-1,1]] if not spherical else [arcs+face_of[0,0],0,arcs+face_of[arcs-1,1],arcs-1]
 return eq,nvar,proj

def profile(word,signs,ext,p,spherical):
 eq,nvar,proj=equations(word,signs,ext,p,spherical);sol=lin.solve_affine(eq,nvar,p)
 if sol is None:return {'empty':True,'offset':[],'basis':[],'profile_dimension':None,'fiber_dimension':None}
 point,basis=sol;pp=[point[j] for j in proj];pb=[[v[j] for j in proj] for v in basis]
 rref,pivots=lin.mod_rref(pb,len(proj),p)
 def reduce(v):
  z=[x%p for x in v]
  for row,pivot in zip(rref,pivots):
   c=z[pivot]
   if c:z=[(x-c*y)%p for x,y in zip(z,row)]
  return tuple(z)
 return {'empty':False,'offset':list(reduce(pp)),'basis':[list(x) for x in rref],
  'basis_pivots':pivots,'profile_dimension':len(rref),'fiber_dimension':len(basis)-len(rref),'ambient_dimension':len(proj)}

def old_q3_check(word,signs,ext,spherical,fast):
 old=lin.audit.solve_record(word,signs,ext,3)['tuples'];counts=collections.Counter()
 for t,m in old:counts[tuple(t[1:] if spherical else (t[0],t[1],t[3]))]+=m
 return dict(counts)==lin.expand_profile(fast,3)

def run_record(rec,spherical):
 g=rec['gauss'];n=int(rec['crossings']);words=[sym.transform(g['visits'],g['signs'],g['exterior'],n,b) for b in range(8)]
 result={'id':rec['id'],'crossings':n,'status':rec.get('status'),'parameters':{}}
 for p in PARAMS:
  prof=[profile(w,s,e,p,spherical) for w,s,e in words]
  if p==3:
   for b,(w,s,e) in enumerate(words):
    if not old_q3_check(w,s,e,spherical,prof[b]):raise AssertionError((rec['id'],spherical,b,'W1 p3 did not match current q3'))
  tests={}
  for shift,name in SHIFTS.items():
   witnesses=[]
   for i in range(8):
    j=i^shift;wit=lin.mismatch_witness(prof[i],prof[j],p)
    if wit:witnesses.append({'g':i,'g_xor_shift':j,**wit})
   tests[str(shift)]={'name':name,'status':'obstructed' if witnesses else 'unknown','witness':witnesses[0] if witnesses else None,'mismatch_indices':[x['g'] for x in witnesses]}
  result['parameters'][f'F{p}_W1']=tests
 return result

def move_fixtures():
 rows=[]
 with MOVE_AUDIT.open() as f:
  for line in f:
   z=line.rstrip('\n').split('\t')
   if len(z)==5 and z[0]=='source_visits':continue
   if len(z)!=5:continue
   kind=z[2].split()[0].split('(')[0]
   if kind in ('AddR1','AddR2','R3') and sum(x['kind']==kind for x in rows)<3:
    rows.append({'kind':kind,'source':(list(map(int,z[0].split())),z[1],None),
      'target':(list(map(int,z[3].split())),z[4],None),'move':z[2]})
 return rows

def face_ext(word,signs):
 faces=lin.audit.rotation_faces(word,signs)[1]
 return sorted({a for a,_ in faces[0]})

def direct_profile(word,signs,ext,p,spherical):
 eq,nvar,proj=equations(word,signs,ext,p,spherical);sol=lin.solve_affine(eq,nvar,p)
 if sol is None:return {}
 point,basis=sol;counts=collections.Counter()
 for coeffs in itertools.product(range(p),repeat=len(basis)):
  x=[(point[i]+sum(c*v[i] for c,v in zip(coeffs,basis)))%p for i in range(nvar)]
  counts[tuple(x[j] for j in proj)]+=1
 return dict(counts)

def direct_small_checks(planar_path,sphere_path):
 cases=[];maxdim=0
 for name,path,spherical in [('planar',planar_path,False),('spherical',sphere_path,True)]:
  rows=json.loads(path.read_text())['records'];rows=[r for r in rows if not spherical or r.get('status')=='prime']
  for rec in [r for r in rows if int(r['crossings'])<=3][:8]:
   g=rec['gauss'];words=[sym.transform(g['visits'],g['signs'],g['exterior'],int(rec['crossings']),b) for b in range(8)]
   for p in PARAMS:
    for bit,(w,s,e) in enumerate(words):
     eq,nvar,proj=equations(w,s,e,p,spherical);sol=lin.solve_affine(eq,nvar,p);dim=len(sol[1]) if sol else 0;maxdim=max(maxdim,dim)
     if dim>5:raise RuntimeError(f'W1 exhaustive dimension cap exceeded at {name} {rec["id"]} p={p} bit={bit}')
     if direct_profile(w,s,e,p,spherical)!=lin.expand_profile(profile(w,s,e,p,spherical),p):raise AssertionError((name,rec['id'],p,bit))
     cases.append({'dataset':name,'id':rec['id'],'p':p,'bit':bit,'solution_dimension':dim})
 return {'checked_case_count':len(cases),'max_full_solution_dimension':maxdim,'cases':cases}

def move_checks():
 cases=[]
 # Actual planar R1 source/target from the Rust CLI fixture.
 for name,fixture,spherical in [('planar_r1',PLANAR_FIXTURE,False)]:
  (w,s,e)=fixture['source'];(wt,st,et)=fixture['target']
  for p in PARAMS:
   a=profile(w,s,e,p,spherical);b=profile(wt,st,et,p,spherical)
   cases.append({'fixture':name,'move':'R1','p':p,'matches':a==b,'source_profile':a,'target_profile':b})
 for fixture in move_fixtures():
  (w,s,_)=fixture['source'];(wt,st,_)=fixture['target'];e=face_ext(w,s);et=face_ext(wt,st)
  for p in PARAMS:
   a=profile(w,s,e,p,True);b=profile(wt,st,et,p,True)
   cases.append({'fixture':'sphere_move_audit','move':fixture['kind'],'move_data':fixture['move'],'source_visits':w,'source_signs':s,'target_visits':wt,'target_signs':st,'p':p,'matches':a==b,
    'source_profile':a,'target_profile':b})
 return {'fixture_path':str(MOVE_AUDIT),'fixture_sha256':sha(MOVE_AUDIT),'case_count':len(cases),'all_match':all(c['matches'] for c in cases),'cases':cases}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--planar',type=Path,default=sym.DEFAULT_PLANAR);ap.add_argument('--spherical',type=Path,default=sym.DEFAULT_SPHERE);ap.add_argument('--out',type=Path,default=HERE/'results'/'w1_family');args=ap.parse_args()
 candidates=json.load(open(HERE/'results'/'combined_screen_summary.json'))['datasets']
 # The combined screen includes the t=-1 family, which is not used as a filter here.
 basefiles={'planar':(HERE/'results'/'planar_per_diagram.jsonl',HERE/'results'/'planar_arrow_per_diagram.jsonl'),
  'spherical':(HERE/'results'/'spherical_per_diagram.jsonl',HERE/'results'/'spherical_arrow_per_diagram.jsonl')}
 args.out.mkdir(parents=True,exist_ok=True);summary={'schema':'w1-shadow-family-screen-v1','status':'provisional until independent local-move/theory review',
  'family':{'field_primes':PARAMS,'under_positive':'a+1','over_positive':'2a-b+1','under_negative':'a-1','over_negative':'2a-b-1','region_relation':'left_face+right_face=arc_color'},
  'interpretation':'Necessary-invariant obstructions only; equal profiles are UNKNOWN. Results are not consumed as candidate exclusions until move/theory review passes.',
  'cross_checks':{'q3_matches_existing_profiles':'asserted for every transformed screened record','direct_small_field_exhaustive':direct_small_checks(args.planar,args.spherical),'move_sanity':move_checks()},
  'sources':{'planar':{'path':str(args.planar),'sha256':sha(args.planar)},'spherical':{'path':str(args.spherical),'sha256':sha(args.spherical)},'affine_solver_sha256':sha(HERE/'pinned_solver'/'affine_orbit_audit.py')},'datasets':[]}
 if not summary['cross_checks']['move_sanity']['all_match']:
  raise RuntimeError('W1 R-move sanity checks failed; no family screen run')
 for name,path,spherical in [('planar',args.planar,False),('spherical',args.spherical,True)]:
  base_maps={k:{x['id']:x for x in map(json.loads,open(p))} for k,p in zip(('affine','arrow'),basefiles[name])}
  source=json.loads(path.read_text())['records'];source=[r for r in source if not spherical or r.get('status')=='prime']
  rows=[];start=time.monotonic()
  for rec in source:
   allowed=[b for b in ('1','3') if all(base_maps[k][rec['id']]['operations'][b]['status']=='unknown' for k in base_maps)]
   if not allowed:continue
   row=run_record(rec,spherical);row['tested_operations']=allowed
   for b in list(row['parameters'].values()):
    for shift in list(b):
     if shift not in allowed:del b[shift]
   rows.append(row)
  fpath=args.out/f'{name}_per_diagram.jsonl'
  with fpath.open('w') as f:
   for r in rows:f.write(json.dumps(r,separators=(',',':'))+'\n')
  counts=collections.Counter()
  for r in rows:
   for param,ops in r['parameters'].items():
    for b,op in ops.items():counts[(param,b,op['status'])]+=1
  summary['datasets'].append({'name':name,'screened_rows':len(rows),'source_records':len(source),'runtime_seconds':round(time.monotonic()-start,2),
   'per_diagram_path':str(fpath),'per_diagram_sha256':sha(fpath),'counts_by_parameter':{p:{b:{st:counts[p,b,st] for st in ('obstructed','unknown')} for b in ('1','3') if counts[p,b,'obstructed']+counts[p,b,'unknown']} for p in sorted({x[0] for x in counts})}})
 out=args.out/'summary.json';out.write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({'summary':str(out),'sha256':sha(out),'move_sanity':summary['cross_checks']['move_sanity']['all_match'],'counts':[(x['name'],x['screened_rows']) for x in summary['datasets']]},indent=2))
if __name__=='__main__':main()
