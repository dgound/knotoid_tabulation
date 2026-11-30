#!/usr/bin/env python3
"""Independent free-group, source-diagram and exhaustive permutation checks.
No imports from theta_groups or the extraction agents' implementations.
"""
from pathlib import Path
import itertools,json
from source_geometry import convert,presentation,free,inverse,cyclic
ROOT=Path(__file__).resolve().parent
DATA={7:([-1,-2,3,4,-3,2,-5,1,5,-4],'---++',[7,3]),19:([-1,2,-3,4,-5,1,-2,3,5,-4],'---++',[8])}
def product(*ws):return free([x for w in ws for x in w])
def conjugate(p,q):return product(p,q,inverse(p))
def formulas(label,rev,a,b,u,mul,inv,C):
 if label==7 and not rev:
  six=C(b,u);five=C(u,six);two=C(u,a);three=C(five,two);four=C(b,three);h=C(inv(four),u)
  ten=mul(inv(a),inv(b));eleven=C(six,ten);k=C(inv(four),eleven)
  X={1:a,2:two,3:three,4:four,5:five,6:six,7:u,8:h,9:b,10:ten,11:eleven,12:k}
  R=[mul(C(three,four),inv(five)),mul(k,b,h)];keep=(1,9,7)
 elif label==7:
  two=C(inv(u),a);three=C(inv(b),two);four=C(inv(two),three);six=C(b,u);seven=C(four,six);h=C(two,seven)
  ten=mul(inv(b),inv(a));eleven=C(inv(u),ten);k=C(three,eleven)
  X={1:a,2:two,3:three,4:four,5:u,6:six,7:seven,8:h,9:b,10:ten,11:eleven,12:k}
  R=[mul(C(six,four),inv(u)),mul(b,k,h)];keep=(1,9,5)
 elif not rev:
  two=C(u,a);five=C(two,u);three=C(five,two);six=C(inv(b),five);h=C(inv(three),six)
  nine=mul(inv(a),inv(b));k=C(five,nine)
  X={1:a,2:two,3:three,4:u,5:five,6:six,7:h,8:b,9:nine,10:k}
  R=[mul(C(inv(six),three),inv(u)),mul(k,b,h)];keep=(1,8,4)
 else:
  two=C(inv(u),a);three=C(inv(b),two);six=C(three,u);four=C(six,three);h=C(four,six)
  nine=mul(inv(b),inv(a));k=C(three,nine)
  X={1:a,2:two,3:three,4:four,5:u,6:six,7:h,8:b,9:nine,10:k}
  R=[mul(C(inv(two),four),inv(u)),mul(b,k,h)];keep=(1,8,5)
 return X,R,keep

def subst(w,X):return product(*(X[abs(v)] if v>0 else inverse(X[-v]) for v in w))
def compose(p,q):return tuple(p[q[i]-1] for i in range(len(p)))
def pmul(*ps):
 r=tuple(range(1,len(ps[0])+1))
 for p in ps:r=compose(r,p)
 return r
def pinv(p):return tuple(p.index(i)+1 for i in range(1,len(p)+1))
def pc(p,q):return pmul(p,q,pinv(p))
def powp(p,k):return pmul(tuple(range(1,len(p)+1)),*([p]*k))
def ctype(p):
 seen=set();sizes=[]
 for i in range(1,len(p)+1):
  if i in seen:continue
  j=i;s=0
  while j not in seen:seen.add(j);s+=1;j=p[j-1]
  sizes.append(s)
 return sorted(sizes)
def subgroup(gens):
 ident=tuple(range(1,len(gens[0])+1));got={ident};stack=[ident]
 while stack:
  p=stack.pop()
  for q in gens:
   r=compose(p,q)
   if r not in got:got.add(r);stack.append(r)
 return got
def evalword(w,X):return pmul(*(X[abs(v)] if v>0 else pinv(X[-v]) for v in w))
def code(p):return ''.join(map(str,p))
output=[]
for label,(word,signs,path) in DATA.items():
 words,ts,steps=convert(word,signs,path)
 presentations=[];egs=[]
 for rev in [False,True]:
  rels,edge=presentation([w[::-1] for w in words] if rev else words,ts,rev)
  presentations.append(rels);egs.append(edge)
  X,R,keep=formulas(label,rev,[1],[2],[3],product,inverse,conjugate)
  assert [X[g] for g in keep]==[[1],[2],[3]]
  residual=[(i+1,subst(w,X)) for i,w in enumerate(rels) if subst(w,X)]
  assert len(residual)==2
  assert sorted(cyclic(w) for _,w in residual)==sorted(cyclic(w) for w in R)
  n=6 if label==7 else 5;ident=tuple(range(1,n+1));perms=list(itertools.permutations(ident))
  g=(2,3,4,1,5)
  cases=[((0,0),(2,3,1,4,5,6),(2,1,3,5,6,4))] if label==7 else [(ij,powp(g,ij[0]),powp(g,ij[1])) for ij in [(1,1),(1,2),(2,1)]]
  rows=[];rawsuccess=0
  for ij,a,b in cases:
   central=[p for p in perms if compose(p,a)==compose(a,p) and compose(p,b)==compose(b,p)]
   us=[p for p in perms if ctype(p)==ctype(a)]
   for u in us:
    Y,S,_=formulas(label,rev,a,b,u,pmul,pinv,pc)
    checks=[evalword(w,Y)==ident for w in rels]
    assert all(checks)==all(s==ident for s in S)
    # Every reconstructed meridian has correct conjugacy type when relators hold.
    if all(checks):
     assert all(ctype(Y[t])==ctype(Y[e[0]]) for e in edge for t in e)
    tail=len(subgroup([Y[e[0]] for e in edge]));head=len(subgroup([Y[e[-1]] for e in edge]))
    ok=all(checks) and (tail,head)==((18,24) if label==7 else (4,20))
    rawsuccess+=ok
    if label==7:
     eligible=any(u[i-1]>3 for i in range(1,4))
     representative=u==min(pc(c,u) for c in central)
    else:
     eligible=u[4]!=5
     representative=u[0]==1
    if not eligible:assert not ok
    if eligible and representative:
     assert len({pc(c,u) for c in central})==len(central)
     rows.append({'ij':ij,'u':code(u),'relations':all(checks),'success':ok,'tail':tail,'head':head,'h':code(Y[edge[0][-1]]),'images':{str(i):code(p) for i,p in Y.items()},'residuals':[code(s) for s in S]})
  assert len(rows)==(12 if label==7 else 15)
  count=sum(r['success'] for r in rows)
  assert rawsuccess==count*(3 if label==7 else 4)
  expected={(7,False):0,(7,True):1,(19,False):2,(19,True):3}
  assert count==expected[label,rev]
  output.append({'label':label,'reverse':rev,'source_word':word,'source_signs':signs,'theta_words':words,'theta_signs':ts,'shortcut':steps,'relations':rels,'retained':keep,'free_images':X,'residual_relation_numbers':[i for i,w in residual],'free_residuals':R,'table':rows,'classes':count,'raw_count':count*(720 if label==7 else 120)})
  print(label,rev,'all free-group identities and',len(rows),'normalized rows PASS; classes',count)
 mapping={new:-old for eo,en in zip(egs[0],egs[1]) for old,new in zip(eo[::-1],en)}
 transformed=[cyclic([mapping[abs(v)]*(1 if v>0 else -1) for v in rel]) for rel in presentations[1]]
 expected=[cyclic(w) for w in presentations[0]]
 assert transformed[:-2]==expected[:-2] and transformed[-2:]==expected[-2:][::-1]
 assert {abs(mapping[e[0]]) for e in egs[1]}=={e[-1] for e in egs[0]}
 print(label,'source geometry and vertex-exchanging inverse-meridian isomorphism PASS')
(ROOT/'audit_new_pairs.json').write_text(json.dumps(output,indent=2)+'\n')
