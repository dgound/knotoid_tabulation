#!/usr/bin/env python3
"""Two-parameter Alexander-shadow necessary screen on remaining candidates."""
import argparse,collections,hashlib,json,itertools,time
from pathlib import Path
import recompute_alexander_family as lin
import recompute_w1_family as w1
import recompute_symmetry_screen as sym
HERE=Path(__file__).resolve().parent
PARAMS={3:[1,2],5:[1,2,3,4],7:[1,2,3,4,5,6]}
ALL_PARAMS=[(p,s,t) for p,ss in PARAMS.items() for s in ss for t in range(1,p)]
SHIFTS={1:'mirror',3:'rotation'}

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def equations(word,signs,exterior,p,s,t,spherical):
 faces,face_of,ext,arcs=lin.geometry(word,signs,exterior);nvar=arcs+len(faces);eq=[]
 def add(terms,rhs=0):
  row=[0]*(nvar+1)
  for j,c in terms:row[j]=(row[j]+c)%p
  row[nvar]=rhs%p;eq.append(row)
 invs=pow(s,-1,p);invt=pow(t,-1,p)
 for c,sgn in enumerate(signs,1):
  x=word.index(-c);y=word.index(c)
  if sgn=='+':
   add([(x+1,1),(x,-t),(y,-(1-t*invs))])
   add([(y+1,1),(y,-invs)])
  else:
   add([(x+1,1),(x,-invt),(y,-(1-s*invt))])
   add([(y+1,1),(y,-s)])
 for a in range(arcs):
  add([(arcs+face_of[a,1],1),(arcs+face_of[a,0],-t),(a,-1)])
 proj=[arcs+face_of[0,0],0,arcs+face_of[arcs-1,1],arcs-1] if spherical else [arcs+ext,arcs+face_of[0,0],arcs+face_of[arcs-1,1]]
 return eq,nvar,proj

def profile(word,signs,ext,p,s,t,spherical):
 eq,nvar,proj=equations(word,signs,ext,p,s,t,spherical);sol=lin.solve_affine(eq,nvar,p)
 if sol is None:return {'empty':True,'offset':[],'basis':[],'profile_dimension':None,'fiber_dimension':None}
 point,basis=sol;pp=[point[j] for j in proj];pb=[[v[j] for j in proj] for v in basis]
 rref,pivots=lin.mod_rref(pb,len(proj),p)
 offset=list(pp)
 for row,pivot in zip(rref,pivots):
  c=offset[pivot]%p
  if c:offset=[(x-c*y)%p for x,y in zip(offset,row)]
 return {'empty':False,'offset':offset,'basis':[list(x) for x in rref],'basis_pivots':pivots,
  'profile_dimension':len(rref),'fiber_dimension':len(basis)-len(rref),'ambient_dimension':len(proj)}

def direct_profile(word,signs,ext,p,s,t,spherical):
 eq,nvar,proj=equations(word,signs,ext,p,s,t,spherical);sol=lin.solve_affine(eq,nvar,p)
 if sol is None:return {}
 point,basis=sol;counts=collections.Counter()
 for coeffs in itertools.product(range(p),repeat=len(basis)):
  x=[(point[i]+sum(c*v[i] for c,v in zip(coeffs,basis)))%p for i in range(nvar)]
  counts[tuple(x[j] for j in proj)]+=1
 return dict(counts)

def run_record(rec,spherical,operations):
 g=rec['gauss'];n=int(rec['crossings']);words=[sym.transform(g['visits'],g['signs'],g['exterior'],n,b) for b in range(8)]
 result={'id':rec['id'],'crossings':n,'published_status':rec.get('status'),'tested_operations':operations,'parameters':{}}
 for p,s,t in ALL_PARAMS:
  profiles=[profile(w,sg,e,p,s,t,spherical) for w,sg,e in words]
  if t==p-1:
   old_profiles=[lin.canonical_profile(w,sg,e,p,s,spherical) for w,sg,e in words]
   if any(not (a.get('empty') and b.get('empty')) and (a.get('empty')!=b.get('empty') or (not a.get('empty') and any(a[k]!=b[k] for k in ('offset','basis','profile_dimension','fiber_dimension','ambient_dimension')))) for a,b in zip(profiles,old_profiles)):
    raise AssertionError((rec['id'],spherical,p,s,t,'t=-1 slice differs'))
   if p==5 and s==3:
    for bit,(w,sg,e) in enumerate(words):
     old=lin.audit.solve_record(w,sg,e,p)['tuples'];counts=collections.Counter()
     for tup,m in old:counts[tuple(tup[1:] if spherical else (tup[0],tup[1],tup[3]))]+=m
     if dict(counts)!=lin.expand_profile(profiles[bit],p):raise AssertionError((rec['id'],spherical,bit,'p5 s3 t=-1 mismatch'))
  tests={}
  for shift in operations:
   witnesses=[]
   for i in range(8):
    j=i^int(shift);witness=lin.mismatch_witness(profiles[i],profiles[j],p)
    if witness:witnesses.append({'g':i,'g_xor_shift':j,**witness})
   tests[shift]={'name':SHIFTS[int(shift)],'status':'obstructed' if witnesses else 'unknown',
      'witness':witnesses[0] if witnesses else None,'mismatch_indices':[x['g'] for x in witnesses]}
  result['parameters'][f'F{p}_s{s}_t{t}']=tests
 return result

def move_checks():
 cases=[];fixtures=w1.move_fixtures()
 for p,s,t in ALL_PARAMS:
  a=profile(*PLANAR_SOURCE,p,s,t,False);b=profile(*PLANAR_TARGET,p,s,t,False)
  cases.append({'fixture':'planar_r1','move':'R1','p':p,'s':s,'t':t,'matches':a==b})
  for fixture in fixtures:
   source=fixture['source'];target=fixture['target'];sw,ss,_=source;tw,ts,_=target
   se=w1.face_ext(sw,ss);te=w1.face_ext(tw,ts)
   a=profile(sw,ss,se,p,s,t,True);b=profile(tw,ts,te,p,s,t,True)
   cases.append({'fixture':'sphere_move_audit','move':fixture['kind'],'p':p,'s':s,'t':t,'matches':a==b,
     'source_visits':sw,'source_signs':ss,'target_visits':tw,'target_signs':ts})
 return {'case_count':len(cases),'all_match':all(x['matches'] for x in cases),'cases':cases,
   'sphere_move_fixture_path':str(w1.MOVE_AUDIT),'sphere_move_fixture_sha256':sha(w1.MOVE_AUDIT),
   'planar_fixture':{'source':{'visits':PLANAR_SOURCE[0],'signs':PLANAR_SOURCE[1],'exterior':PLANAR_SOURCE[2]},
      'target':{'visits':PLANAR_TARGET[0],'signs':PLANAR_TARGET[1],'exterior':PLANAR_TARGET[2]}}}

PLANAR_SOURCE=([-1,1],'-',[0,1,2]);PLANAR_TARGET=([],'',[0])

def direct_small_checks(planar_path,sphere_path):
 out=[];maxdim=0
 for name,path,spherical in [('planar',planar_path,False),('spherical',sphere_path,True)]:
  records=json.loads(path.read_text())['records'];records=[r for r in records if not spherical or r.get('status')=='prime']
  for rec in [r for r in records if int(r['crossings'])<=3][:5]:
   g=rec['gauss'];n=int(rec['crossings']);words=[sym.transform(g['visits'],g['signs'],g['exterior'],n,b) for b in range(8)]
   for p,s,t in ALL_PARAMS:
    for bit,(word,sg,ext) in enumerate(words):
     eq,nvar,proj=equations(word,sg,ext,p,s,t,spherical);sol=lin.solve_affine(eq,nvar,p);dim=len(sol[1]) if sol else 0;maxdim=max(maxdim,dim)
     if dim>5:raise RuntimeError(f'exhaustive check dimension cap: {rec["id"]} p{p}s{s}t{t} bit{bit}')
     got=direct_profile(word,sg,ext,p,s,t,spherical);fast=lin.expand_profile(profile(word,sg,ext,p,s,t,spherical),p)
     if got!=fast:raise AssertionError((name,rec['id'],p,s,t,bit))
     out.append({'dataset':name,'id':rec['id'],'p':p,'s':s,'t':t,'bit':bit,'dimension':dim})
 return {'case_count':len(out),'max_full_solution_dimension':maxdim,'cases':out}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--planar',type=Path,default=sym.DEFAULT_PLANAR);ap.add_argument('--spherical',type=Path,default=sym.DEFAULT_SPHERE);ap.add_argument('--out',type=Path,default=HERE/'results'/'alexander_two_parameter');args=ap.parse_args()
 move=move_checks()
 if not move['all_match']:raise RuntimeError('move sanity check failed; will not run/use family screen')
 small=direct_small_checks(args.planar,args.spherical)
 # Candidate filtering is based only on independently computed affine Np, direct arrow, and reviewed W1 family.
 ledgers={}
 for name in ('planar','spherical'):
  np={r['id']:r for r in map(json.loads,open(HERE/'results'/f'{name}_per_diagram.jsonl'))}
  arrow={r['id']:r for r in map(json.loads,open(HERE/'results'/f'{name}_arrow_per_diagram.jsonl'))}
  w1rows={r['id']:r for r in map(json.loads,open(HERE/'results'/'w1_family'/f'{name}_per_diagram.jsonl'))}
  ledgers[name]={}
  for ident,rec in np.items():
   ops=[]
   for bit in ('1','3'):
    if np[ident]['operations'][bit]['status']=='unknown' and arrow[ident]['operations'][bit]['status']=='unknown' and all(x[bit]['status']=='unknown' for x in w1rows[ident]['parameters'].values()):ops.append(bit)
   if ops:ledgers[name][ident]=ops
 args.out.mkdir(parents=True,exist_ok=True)
 summary={'schema':'two-parameter-alexander-shadow-screen-v1','status':'candidate exclusion permitted only after reviewed local-move checks; equal signatures remain UNKNOWN.',
  'family':{'primes':PARAMS,'parameters':'all nonzero s,t in each field','under_positive':'t*a+(1-t/s)*b','over_positive':'s^-1*b','under_negative':'t^-1*a+(1-s/t)*b','over_negative':'s*b','directed_region_rule':'face_of(a,1)=t*face_of(a,0)+arc_color',
   'profile':'planar outer/tail/head region colors; sphere tail/head region and endpoint arc colors, exterior summed out',
   'method':'modular Gaussian elimination; affine image canonical offset+projected-kernel RREF+fiber exponent; no nullspace enumeration in the screen'},
  'interpretation':'Only a profile mismatch obstructs a candidate; equality is UNKNOWN. The t=-1 slice is checked exactly against the earlier one-parameter implementation for every screened row/transform/parameter where available.',
  'cross_checks':{'move_sanity':move,'small_direct_exhaustive':small,'t_minus_one_slice':'asserted equal to prior one-parameter signature for p=3,5,7; p5,s3 additionally asserted against full existing W2 tuple counts.'},
  'inputs':{'planar':{'path':str(args.planar),'sha256':sha(args.planar)},'spherical':{'path':str(args.spherical),'sha256':sha(args.spherical)},
    'candidate_rule':'affine and direct-arrow screens unknown, and all reviewed W1-family values unknown for each tested operation.'},'datasets':[]}
 for name,path,spherical in [('planar',args.planar,False),('spherical',args.spherical,True)]:
  records=json.loads(path.read_text())['records'];records=[r for r in records if not spherical or r.get('status')=='prime']
  targets=ledgers[name];rows=[];start=time.monotonic()
  for rec in records:
   if rec['id'] not in targets:continue
   rows.append(run_record(rec,spherical,targets[rec['id']]))
  fpath=args.out/f'{name}_per_diagram.jsonl'
  with fpath.open('w') as f:
   for row in rows:f.write(json.dumps(row,separators=(',',':'))+'\n')
  counts=collections.Counter()
  for row in rows:
   for param,ops in row['parameters'].items():
    for bit,x in ops.items():counts[(param,bit,x['status'])]+=1
  summary['datasets'].append({'name':name,'screened_rows':len(rows),'candidate_rows_by_operation':{b:sum(b in op for op in targets.values()) for b in ('1','3')},
   'remaining_unknowns_after_all_parameters':{b:[r['id'] for r in rows if b in r['tested_operations'] and all(v[b]['status']=='unknown' for v in r['parameters'].values())] for b in ('1','3')},
   'runtime_seconds':round(time.monotonic()-start,2),'per_diagram_path':str(fpath),'per_diagram_sha256':sha(fpath),
   'counts_by_parameter':{p:{b:{st:counts[p,b,st] for st in ('obstructed','unknown')} for b in ('1','3') if counts[p,b,'obstructed']+counts[p,b,'unknown']} for p in sorted({x[0] for x in counts})}})
 out=args.out/'summary.json';out.write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({'summary':str(out),'sha256':sha(out),'move_sanity':move['all_match'],'small_cases':small['case_count'],'datasets':[(x['name'],x['screened_rows']) for x in summary['datasets']]},indent=2))
if __name__=='__main__':main()
