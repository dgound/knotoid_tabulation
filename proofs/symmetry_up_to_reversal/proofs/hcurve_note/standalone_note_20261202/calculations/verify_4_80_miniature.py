from itertools import permutations, product
from pathlib import Path
from collections import Counter, deque
# A permutation is tuple of its images of 1..5; multiplication x*y means x after y (rightmost acts first).
I=(1,2,3,4,5)
def mul(x,y): return tuple(x[y[i]-1] for i in range(5))
def inv(x):
 z=[0]*5
 for i,a in enumerate(x,1):z[a-1]=i
 return tuple(z)
def pw(x,n):
 if n<0:return pw(inv(x),-n)
 z=I
 for _ in range(n):z=mul(z,x)
 return z
def cyc(parts):
 x=list(I); used=set()
 for part in parts:
  if len(part)>1:
   for a,b in zip(part,part[1:]+part[:1]):x[a-1]=b
  used.update(part)
 return tuple(x)
def ctype(x):
 seen=set(); lens=[]
 for i in range(1,6):
  if i in seen:continue
  j=i;n=0
  while j not in seen: seen.add(j);n+=1;j=x[j-1]
  lens.append(n)
 return tuple(sorted(lens,reverse=True))
def order(x):
 y=I
 for n in range(1,61):
  y=mul(y,x)
  if y==I:return n
 return None
perms=list(permutations(range(1,6)))
allp=list(perms)
DT=[p for p in allp if ctype(p)==(2,2,1)]
T=[p for p in allp if ctype(p)==(2,1,1,1)]
C3=[p for p in allp if ctype(p)==(3,1,1)]
C4=[p for p in allp if ctype(p)==(4,1)]
def conj(g,x):return mul(mul(g,x),inv(g))

def check_case(label,u0,c0,dtype,expected,fulltypes):
 # verify unique simultaneous conjugacy orbit, count 60 ordered pairs
 uc=[]
 for u in DT:
  for c in (T if order(mul(u0,c0))==4 else DT):
   if order(mul(u,c))==order(mul(u0,c0)):uc.append((u,c))
 orb=[]; unseen=set(uc)
 while unseen:
  x=next(iter(unseen)); O={(conj(g,x[0]),conj(g,x[1])) for g in allp}
  O &= set(uc); orb.append(len(O));unseen-=O
 Btype=(2,2,1)
 Bs=allp; Ds=[x for x in allp if ctype(x)==dtype]
 pairs=[]
 for b,d in product(Bs,Ds):
  p=mul(mul(c0,b),inv(c0)); q=mul(mul(d,b),inv(d))
  a=mul(mul(p,u0),inv(p))
  # exact sole relation from pinned two inverse relators
  lhs=mul(mul(inv(d),a),d)
  rhs=mul(mul(mul(mul(mul(inv(c0),inv(a)),q),p),inv(q)),mul(a,c0))
  if lhs!=rhs:continue
  u=mul(mul(inv(p),a),p)
  v=mul(mul(mul(inv(p),q),p),I)
  edge=[u,c0,d,mul(mul(inv(u),inv(c0)),I),mul(mul(inv(v),inv(d)),I)]
  if tuple(ctype(x) for x in edge)==fulltypes:pairs.append((b,d))
 print(label, 'adm pairs',len(uc),'orbits',orb,'fixed enumeration',len(Bs)*len(Ds),'solutions',len(pairs))
 for b,d in pairs:print('  b=',cycle_string(b),'d=',cycle_string(d))
 assert len(uc)==60 and orb==[60]
 assert len(pairs)==expected
 return pairs

def cycle_string(x):
 seen=set();out=[]
 for i in range(1,6):
  if i not in seen:
   j=i;cy=[]
   while j not in seen:seen.add(j);cy.append(j);j=x[j-1]
   if len(cy)>1:out.append('('+''.join(map(str,cy))+')')
 return ''.join(out) or '()'
def cycle_repr(x):return x

# Exact presentation and reconstruction cross-checks against the pinned input.
BASE=Path(__file__).resolve().parent.parent.parent
EVID=Path(__file__).resolve().parent/'verification'/'s5'/'inputs'/'4_80.txt'
import hashlib,json
J=json.loads((Path(__file__).resolve().parent/'4_80_verification.json').read_text())
assert hashlib.sha256(EVID.read_bytes()).hexdigest()==J['input_sha256']
EL=json.loads((Path(__file__).resolve().parent/'verification'/'root_elimination_verification.json').read_text())
assert next(r for r in EL['results'] if r['id']=='4_80')['verified']
rr,rr2=[tuple(x) for x in J['reduced_relators_signed_free_positions']]
assert tuple(-x for x in reversed(rr))==rr2
# Signed free words use 1=a, 2=b, 3=c, 4=d.
def red(w):
 out=[]
 for x in w:
  if out and out[-1]==-x:out.pop()
  else:out.append(x)
 return tuple(out)
def invw(w):return tuple(-x for x in reversed(w))
def W(*ws):return red(tuple(x for w in ws for x in w))
a,b,c,d=( (1,), (2,), (3,), (4,) )
p=W(c,b,invw(c)); q=W(d,b,invw(d))
u=W(invw(p),a,p); v=W(invw(p),q,p)
lhs=W(invw(d),a,d)
rhs=W(invw(c),invw(a),q,p,invw(q),a,c)
assert rr==W(lhs,invw(rhs))
REC={int(k):tuple(v) for k,v in J['reconstruction_words_zero_based_original_index'].items()}
assert REC[0]==u and REC[9]==c and REC[10]==d
assert REC[11]==W(invw(u),invw(c))
# In a free group, conjugacy is detected by cyclically reduced words being cyclic rotations.
def cyc(w):
 w=list(red(w))
 while len(w)>1 and w[0]==-w[-1]:w=w[1:-1]
 return tuple(w)
def conjugate_free(x,y):
 X=cyc(x);Y=cyc(y)
 return len(X)==len(Y) and any(X[i:]+X[:i]==Y for i in range(len(X)))
assert conjugate_free(REC[14],W(invw(v),invw(d)))
def cyc_perm(parts):
 x=list(I)
 for part in parts:
  if len(part)>1:
   for aa,bb in zip(part,part[1:]+part[:1]):x[aa-1]=bb
 return tuple(x)
# P and reversed P conditions; all S5 values of b are tested (no assumed class restriction).
uP=cyc_perm([(1,2),(3,4)]); cP=cyc_perm([(1,3)])
uT=cyc_perm([(1,2),(4,5)]); cT=cyc_perm([(2,3),(4,5)])
# cyc_perm helper uses the same permutation convention.
def test(label,u0,c0,dtype,expected,fulltypes):
 cclass=ctype(c0); target_order=order(mul(u0,c0))
 admissible=[(u,c_) for u in DT for c_ in allp if ctype(c_)==cclass and order(mul(u,c_))==target_order]
 seen=set(admissible); orbit_sizes=[]
 while seen:
  pair=next(iter(seen)); orb={(conj(g,pair[0]),conj(g,pair[1])) for g in allp}&set(admissible)
  orbit_sizes.append(len(orb));seen-=orb
 assert len(admissible)==60 and orbit_sizes==[60]
 Bs=allp; Ds=[x for x in allp if ctype(x)==dtype]
 solutions=[]
 for b_,d_ in product(Bs,Ds):
  p_=mul(mul(c0,b_),inv(c0)); q_=mul(mul(d_,b_),inv(d_)); a_=mul(mul(p_,u0),inv(p_))
  left=mul(mul(inv(d_),a_),d_)
  right=mul(mul(mul(mul(mul(inv(c0),inv(a_)),q_),p_),inv(q_)),mul(a_,c0))
  if left!=right:continue
  u_=mul(mul(inv(p_),a_),p_); v_=mul(mul(mul(inv(p_),q_),p_),I)
  ed=[u_,c0,d_,mul(inv(u_),inv(c0)),mul(inv(v_),inv(d_))]
  if tuple(ctype(x) for x in ed)==fulltypes:solutions.append((b_,d_))
 assert len(Bs)*len(Ds)==(2400 if dtype==(3,1,1) else 3600)
 assert len(solutions)==expected
 assert all(ctype(b_)==(2,2,1) for b_,_ in solutions)
 reduced=[(b_,d_) for b_,d_ in product(DT,Ds) if (b_,d_) in solutions]
 assert reduced==solutions
 print(label, 'admissible (u,c) pairs=',len(admissible),'simultaneous-conjugacy orbits=',orbit_sizes,'all-S5 candidates=',len(Bs)*len(Ds),'type-forced candidates=',len(DT)*len(Ds),'solutions=',len(solutions))
 for b_,d_ in solutions:print(' ',cycle_string(b_),cycle_string(d_))
 return solutions

solP=test('P',uP,cP,(3,1,1),4,((2,2,1),(2,1,1,1),(3,1,1),(4,1),(2,2,1)))
solT=test('T(P)',uT,cT,(4,1),6,((2,2,1),(2,2,1),(4,1),(3,1,1),(2,1,1,1)))
assert all(order(mul(uP,cP))==4 for _ in [0]) and order(mul(uT,cT))==3
print('Pinned reconstruction, inverse relator, equation, meridian classes, and exact 4_80 counts verified.')
