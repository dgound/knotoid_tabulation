#!/usr/bin/env python3
"""Necessary-invariant screen using constant-automorphism biquandles.

Finite operations follow Horvat, *Constructing biquandles*, §2:
U(x,y)=f(x▷y), O(x,y)=f(x).  A coloring at a positive crossing sends
(under_in, over_in) to (under_out, over_out) by F; a negative crossing uses
F^{-1}.  Region propagation is r -> f(r▷a), with inverse
f^{-1}(r)▷^{-1}a.  Equality is reported as unknown, never as equivalence.
"""
import argparse, collections, hashlib, importlib.util, itertools, json, sys, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
PIN=HERE/'pinned_solver';sys.path.insert(0,str(PIN))
import affine_orbit_audit as audit
import recompute_symmetry_screen as sym
import screen_conjugation_quandles as cq

PLANAR=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
SPHERE=Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/spherical-through-6.json')
CANDIDATES=HERE/'results'/'validated_screen_summary.json'
HORVAT='https://arxiv.org/pdf/1810.03027v4'

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def compose(a,b):return tuple(a[b[i]] for i in range(len(a)))
def invperm(a):
 out=[0]*len(a)
 for i,j in enumerate(a):out[j]=i
 return tuple(out)
def cycle_from(cycle,n):
 p=list(range(n))
 for i,x in enumerate(cycle):p[x]=cycle[(i+1)%len(cycle)]
 return tuple(p)

def representative_group_elements():
 return {'id':(0,1,2,3),'(12)':cycle_from((0,1),4),
  '(12)(34)':compose(cycle_from((0,1),4),cycle_from((2,3),4)),
  '(123)':cycle_from((0,1,2),4),'(1234)':cycle_from((0,1,2,3),4)}

def make_f(quandle,g):
 elems=[tuple(x) for x in quandle['elements']];idx={x:i for i,x in enumerate(elems)};gi=invperm(g)
 out=[]
 for x in elems:
  # Conjugation convention x▷y = y^-1 x y; f is conjugation by g.
  z=compose(gi,compose(x,g))
  if z not in idx:raise ValueError('automorphism left quandle carrier')
  out.append(idx[z])
 return tuple(out)

def systems():
 groups={
  'S4_transpositions_q6':['id','(12)','(12)(34)','(123)','(1234)'],
  'S4_4cycles_q6':['id','(12)','(12)(34)','(123)','(1234)'],
  'A4_3cycle_class_A_q4':['id','(12)(34)','(123)'],
  'A4_3cycle_class_B_q4':['id','(12)(34)','(123)'],
 }
 reps=representative_group_elements()
 for q in cq.conjugation_tables():
  for label in groups[q['name']]:
   yield q,label,make_f(q,reps[label])

def quandle_inverse(table):
 out=[[0]*len(table) for _ in table]
 for x,row in enumerate(table):
  for y,z in enumerate(row):out[z][y]=x
 return out

def ops(q,f):
 t=q['table'];it=q['inverse'];fi=[0]*len(f)
 for x,y in enumerate(f):fi[y]=x
 n=len(f)
 U=[[f[t[x][y]] for y in range(n)] for x in range(n)]
 O=[[f[x] for _ in range(n)] for x in range(n)]
 F=lambda x,y:(U[x][fi[y]],fi[y])
 # F^-1(u,v)=(f^-1(u)▷^-1 v, f(v)).
 Finv=lambda x,y:(it[fi[x]][y],f[y])
 region=lambda r,a:f[t[r][a]]
 region_inv=lambda r,a:it[fi[r]][a]
 return U,O,F,Finv,region,region_inv,fi

def validate_system(q,label,f):
 t=q['table'];it=q['inverse'];n=len(t);U,O,F,Finv,region,region_inv,fi=ops(q,f)
 # f is a quandle automorphism and both operation families are bijective.
 for x,y in itertools.product(range(n),repeat=2):
  assert f[t[x][y]]==t[f[x]][f[y]],(q['name'],label,'f not automorphism',x,y)
  assert U[x][x]==O[x][x]==f[x]
 # Horvat Definition 2.2: for constant β_y=f, the indexed composition
 # condition is f∘f=f∘f, and y↦β_y(y)=f(y) must be a permutation.
 assert len(set(f))==n
 for x,y in itertools.product(range(n),repeat=2):
  lhs=tuple(f[f[z]] for z in range(n))
  rhs=tuple(f[f[z]] for z in range(n))
  assert lhs==rhs
 for y in range(n):
  assert len({U[x][y] for x in range(n)})==n
  assert len({O[x][y] for x in range(n)})==n
 # The colored braid switch is obtained from the crossing map F by swapping
 # its two outgoing strand colors.  Do not confuse it with the raw pair
 # (O(y,x), U(x,y)), which uses a different convention.
 switch=lambda x,y:(F(x,y)[1],F(x,y)[0])
 outs=[switch(x,y) for x,y in itertools.product(range(n),repeat=2)]
 assert len(set(outs))==n*n,(q['name'],label,'braid switch not bijection')
 for x,y in itertools.product(range(n),repeat=2):
  z=F(x,y);assert Finv(*z)==(x,y),(q['name'],label,'F inverse')
  z=Finv(x,y);assert F(*z)==(x,y),(q['name'],label,'F inverse other side')
 # Yang-Baxter for the crossing switch, exhaustive over Q^3.
 def s12(a):x,y,z=a;u,v=switch(x,y);return u,v,z
 def s23(a):x,y,z=a;u,v=switch(y,z);return x,u,v
 for triple in itertools.product(range(n),repeat=3):
  left=s12(s23(s12(triple)));right=s23(s12(s23(triple)))
  assert left==right,(q['name'],label,'Yang-Baxter',triple,left,right)
 # Constant-structure exchange identity for the shadow action.
 for r,a,b in itertools.product(range(n),repeat=3):
  lhs=region(region(r,a),O[b][a])
  rhs=region(region(r,b),U[a][b])
  assert lhs==rhs,(q['name'],label,'shadow exchange',r,a,b,lhs,rhs)
 # Region maps must be mutual inverses for each arc color.
 for r,a in itertools.product(range(n),repeat=2):
  assert region_inv(region(r,a),a)==r
  assert region(region_inv(r,a),a)==r
 return {'quandle':q['name'],'f':label,'order':n,'automorphism':True,
  'constant_structure_condition':True,'diagonal_condition':True,
  'idempotence':True,'operation_bijections':True,'braid_switch_bijection':True,
  'positive_negative_inverse':True,'yang_baxter':True,'shadow_exchange':True,
  'region_inverse':True}

def arc_colorings(word,signs,q,f):
 n=len(signs);qsize=len(q['table']);_,_,F,Finv,_,_,_=ops(q,f)
 over=[None]*(n+1);under=[None]*(n+1)
 for i,v in enumerate(word):
  if v>0:over[v]=i
  else:under[-v]=i
 def rec(i,colors,done):
  if i==2*n:
   if all(x is not None for x in colors):yield tuple(colors)
   return
  if colors[i] is None:return
  c=abs(word[i])
  if c in done:
   yield from rec(i+1,colors,done);return
  ui=under[c];oi=over[c];other=oi if i==ui else ui
  possible=(colors[other],) if colors[other] is not None else range(qsize)
  for val in possible:
   if i==ui:uc,oc=colors[ui],val
   else:uc,oc=val,colors[oi]
   if signs[c-1]>0:uout,oout=F(uc,oc)
   else:uout,oout=Finv(uc,oc)
   cc=colors.copy()
   if cc[other] is None:cc[other]=val
   if cc[ui+1] is not None and cc[ui+1]!=uout:continue
   if cc[oi+1] is not None and cc[oi+1]!=oout:continue
   cc[ui+1]=uout;cc[oi+1]=oout
   yield from rec(i+1,cc,done|{c})
 for seed in range(qsize):
  cc=[None]*(2*n+1);cc[0]=seed
  yield from rec(0,cc,frozenset())

def region_coloring(arcs,nfaces,ext,adj,q,f,seed):
 _,_,_,_,forward,backward,_=ops(q,f)
 colors=[None]*nfaces;colors[ext]=seed;stack=[ext]
 while stack:
  r=stack.pop()
  for other,arc,is_forward in adj[r]:
   wanted=forward(colors[r],arcs[arc]) if is_forward else backward(colors[r],arcs[arc])
   if colors[other] is None:colors[other]=wanted;stack.append(other)
   elif colors[other]!=wanted:return None
 return colors if all(x is not None for x in colors) else None

def invariant(word,signs,exterior,q,f,spherical):
 faces,ext,rtail,rhead,adj,face_of=cq.face_geometry(word,signs,exterior)
 counts=collections.Counter();arc_color_count=0;extensions=0
 for arcs in arc_colorings(word,signs,q,f):
  arc_color_count+=1
  for seed in range(len(q['table'])):
   regs=region_coloring(arcs,len(faces),ext,adj,q,f,seed)
   if regs is None:continue
   extensions+=1
   key=(regs[rtail],arcs[0],regs[rhead],arcs[-1]) if spherical else (seed,regs[rtail],arcs[0],regs[rhead],arcs[-1])
   counts[key]+=1
 return counts,{'arc_colorings':arc_color_count,'valid_region_extensions':extensions,'profile_keys':len(counts)}

def move_sanity(all_systems):
 rows=[]
 for q,label,f in all_systems:
  # Plane curl fixture and all published sphere move-audit source/target pairs.
  cases=[('planar_R1',cq.PLANAR_R1['source'],cq.PLANAR_R1['target'],False)]
  for e in cq.move_fixture_rows():
   sw,ss,_=e['source'];tw,ts,_=e['target']
   cases.append((e['kind'],(sw,ss,cq.exterior_for(sw,ss)),(tw,ts,cq.exterior_for(tw,ts)),True))
  for kind,src,dst,sphere in cases:
   a,_=invariant(src[0],src[1],src[2],q,f,sphere);b,_=invariant(dst[0],dst[1],dst[2],q,f,sphere)
   rows.append({'quandle':q['name'],'f':label,'move':kind,'spherical':sphere,'matches':a==b,'source_total':sum(a.values()),'target_total':sum(b.values())})
 return {'case_count':len(rows),'all_match':all(x['matches'] for x in rows),'cases':rows}

def compare_vector(vector,shift):
 for g in range(8):
  h=g^shift
  if vector[g]!=vector[h]:
   k=next(k for k in sorted(set(vector[g])|set(vector[h])) if vector[g].get(k,0)!=vector[h].get(k,0))
   return {'g':g,'g_xor_shift':h,'color_tuple':list(k),'count_g':vector[g].get(k,0),'count_g_xor_shift':vector[h].get(k,0)}
 return None

def selected_rows(name,records):
 validated=json.loads(CANDIDATES.read_text())['datasets'];vd=next(d for d in validated if d['name']==name)
 byid={r['id']:r for r in records};wanted={}
 for ident in vd['remaining_unknown_ids'].get('3',[]):
  if not byid[ident].get('knotType',False):wanted[ident]=[3]
 if name=='spherical' and '6_86' in vd['remaining_unknown_ids'].get('1',[]):wanted.setdefault('6_86',[]).append(1)
 return wanted

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=HERE/'results'/'constant_biquandles');ap.add_argument('--limit',type=int);ap.add_argument('--benchmark',action='store_true');a=ap.parse_args()
 allsys=list(systems());valid=[validate_system(q,l,f) for q,l,f in allsys]
 moves=move_sanity(allsys)
 if not moves['all_match']:raise RuntimeError('R-move fixture check failed; no symmetry screen run')
 # Identity-f systems must reproduce the independent ordinary-quandle screen
 # on endpoint/region profiles for representative planar and spherical codes.
 geometry=[]
 for q,label,f in allsys:
  if label!='id':continue
  for name,path,sphere,ids in [('planar',PLANAR,False,['1_1','5_945']),('spherical',SPHERE,True,['2_1','6_120'])]:
   recs={r['id']:r for r in json.loads(path.read_text())['records']}
   for ident in ids:
    g=recs[ident]['gauss'];own,_=invariant(g['visits'],[1 if c=='+' else -1 for c in g['signs']],g['exterior'],q,f,sphere)
    raw,_=cq.invariant(g['visits'],[1 if c=='+' else -1 for c in g['signs']],g['exterior'],q,sphere)
    if own!=raw:raise RuntimeError(f'identity f region convention mismatch: {name}/{ident}/{q["name"]}')
    geometry.append({'dataset':name,'id':ident,'quandle':q['name'],'matches_identity_quandle':True})
 a.out.mkdir(parents=True,exist_ok=True);results=[];summary={'schema':'constant-automorphism-biquandle-screen-v1','meaning':'necessary invariant only; equal profiles are unknown, never proof of isotopy','primary_source':{'title':'Eva Horvat, Constructing biquandles, arXiv:1810.03027v4, §2','url':HORVAT,'definitions':'Definition 2.2 and Theorem 2.3: x* y=β_y(x▷y), x* y=β_y(x); constant β_y=f gives U=f∘▷ and O=f. Theorem 2.3 states the resulting operations define a biquandle with underlying quandle Q.'},'provenance':{'planar_catalogue':str(PLANAR),'planar_catalogue_sha256':sha(PLANAR),'spherical_catalogue':str(SPHERE),'spherical_catalogue_sha256':sha(SPHERE),'validated_candidate_summary':str(CANDIDATES),'validated_candidate_summary_sha256':sha(CANDIDATES),'rotation_system_module':str(PIN/'conversion_audit.py'),'rotation_system_sha256':sha(PIN/'conversion_audit.py'),'base_screen_script':str(HERE/'recompute_symmetry_screen.py'),'base_screen_script_sha256':sha(HERE/'recompute_symmetry_screen.py'),'conjugation_quandle_script':str(HERE/'screen_conjugation_quandles.py'),'conjugation_quandle_script_sha256':sha(HERE/'screen_conjugation_quandles.py'),'move_audit':str(cq.MOVES),'move_audit_sha256':sha(cq.MOVES),'screen_script':str(Path(__file__).resolve()),'screen_script_sha256':sha(Path(__file__).resolve())},'systems':valid,'move_sanity':moves,'identity_geometry_crosscheck':geometry,'datasets':[]}
 for name,path,sphere in [('planar',PLANAR,False),('spherical',SPHERE,True)]:
  records=json.loads(path.read_text())['records'];byid={r['id']:r for r in records};targets=selected_rows(name,records);chosen=list(targets)
  if a.limit is not None:chosen=chosen[:a.limit]
  t0=time.monotonic();rows=[]
  for ix,ident in enumerate(chosen,1):
   rec=byid[ident];g=rec['gauss'];vectors={f'{q["name"]}:{l}':[] for q,l,f in allsys}
   for bit in range(8):
    w,sg,e=sym.transform(g['visits'],g['signs'],g['exterior'],int(rec['crossings']),bit);si=[1 if c=='+' else -1 for c in sg]
    for q,label,f in allsys:
     cnt,met=invariant(w,si,e,q,f,sphere);vectors[f'{q["name"]}:{label}'].append(cnt)
   operations={}
   for shift in targets[ident]:
    operations[str(shift)]={key:{'status':'obstructed' if (witness:=compare_vector(v,int(shift))) else 'unknown','witness':witness} for key,v in vectors.items()}
   rows.append({'id':ident,'crossings':int(rec['crossings']),'knotType':bool(rec.get('knotType',False)),'operations':operations})
   if ix%5==0 or ix==len(chosen):print(f'{name}: {ix}/{len(chosen)} ({time.monotonic()-t0:.1f}s)',flush=True)
  out=a.out/f'{name}_per_diagram.jsonl'
  with out.open('w') as f:
   for row in rows:f.write(json.dumps(row,separators=(',',':'))+'\n')
  totals=collections.defaultdict(lambda:{'obstructed':0,'unknown':0});obstructed_ids=collections.defaultdict(list)
  for row in rows:
   for shift,vals in row['operations'].items():
    for system,x in vals.items():
     totals[(shift,system)][x['status']]+=1
     if x['status']=='obstructed':obstructed_ids[(shift,system)].append(row['id'])
  summary['datasets'].append({'name':name,'spherical':sphere,'target_ids':{i:targets[i] for i in chosen},'tested_count':len(rows),'per_diagram':out.name,'sha256':sha(out),'counts_by_operation_and_system':{f'{b}:{q}':v for (b,q),v in totals.items()},'obstructed_ids_by_operation_and_system':{f'{b}:{q}':v for (b,q),v in obstructed_ids.items()},'seconds':round(time.monotonic()-t0,2)})
 summary['comparison']={'transformations':'all eight direct images, bit order as existing symmetry_recomputation bit convention: 1 mirror, 2 reflection, 3 rotation, 4 reversal, 5 reversal+mirror, 6 reversal+reflection, 7 reversal+rotation','criterion':'For each tested bit, compare all eight ordered profile counters V[g] against V[g XOR bit]. Any tuple multiplicity mismatch obstructs that operation; equality is unknown.','planar_profile':'(exterior region, tail-tip region, arc 0, head-tip region, final arc)','sphere_profile':'(tail-tip region, arc 0, head-tip region, final arc), exterior color summed out with multiplicities retained','region_rule':'right-to-left R_a(r)=f(r▷a); inverse R_a^-1(r)=f^-1(r)▷^-1a','crossing_rule':'F(x,y)=(f(x▷f^-1(y)), f^-1(y)); F^-1(x,y)=(f^-1(x)▷^-1 y, f(y))'}
 out=a.out/'summary.json';out.write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps({'summary':str(out),'sha256':sha(out),'datasets':summary['datasets'],'move_checks':moves['case_count']},indent=2))

if __name__=='__main__':main()
