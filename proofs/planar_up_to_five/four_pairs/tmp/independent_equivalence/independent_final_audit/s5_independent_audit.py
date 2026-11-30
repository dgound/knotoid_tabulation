#!/usr/bin/env python3
"""Exact independent S5 calculation, with every original relator checked.
No earlier solver or presentation module is imported. Rightmost acts first.
"""
from itertools import permutations
from pathlib import Path
import json
I=tuple(range(1,6));g=(2,3,4,1,5)
def mul(p,q):return tuple(p[x-1] for x in q)
def inv(p):return tuple(p.index(x)+1 for x in I)
def power(p,n):
 r=I
 for _ in range(n):r=mul(r,p)
 return r
def conj(p,q):return mul(mul(p,q),inv(p))
def string(p):return ''.join(map(str,p))
def elements(gens):
 seen={I};todo=[I]
 while todo:
  x=todo.pop()
  for y in gens:
   z=mul(x,y)
   if z not in seen:seen.add(z);todo.append(z)
 return seen
CROSSINGS=[
 [(2,7,1),(7,2,6),(4,7,3),(6,4,5),(8,-5,7),(3,9,2),(11,-3,10),(5,9,4),(12,-5,11)],
 [(8,2,7),(3,7,2),(6,2,5),(4,5,3),(2,-4,1),(7,9,6),(12,-6,11),(5,9,4),(11,-4,10)]]
def calculate(a,b,u,reverse):
 C=conj
 if not reverse:
  v=C(u,a);w=C(inv(v),u);x=C(b,v);y=C(u,x);z=C(b,y);h=C(inv(z),u)
  ten=mul(inv(a),inv(b));eleven=C(inv(x),ten);k=C(inv(z),eleven)
  X={1:a,2:v,3:x,4:y,5:z,6:w,7:u,8:h,9:b,10:ten,11:eleven,12:k}
  residues=[mul(C(y,z),inv(w)),mul(mul(k,b),h)]
 else:
  v=C(inv(b),u);w=C(inv(v),a);x=C(inv(u),v);y=C(w,u);z=C(b,y);h=C(w,z)
  ten=mul(inv(b),inv(a));eleven=C(inv(v),ten);k=C(inv(y),eleven)
  X={1:a,2:w,3:x,4:v,5:u,6:y,7:z,8:h,9:b,10:ten,11:eleven,12:k}
  residues=[mul(C(z,w),inv(x)),mul(mul(b,k),h)]
 all11=[]
 for out,c,inc in CROSSINGS[int(reverse)]:
  conjugator=X[c] if c>0 else inv(X[-c])
  all11.append(mul(C(conjugator,X[inc]),inv(X[out])))
 vertex_words=([1,9,10],[9,12,8]) if reverse else ([1,10,9],[12,9,8])
 for word in vertex_words:
  product=I
  for j in word:product=mul(product,X[j])
  all11.append(product)
 assert all(r==I for r in residues)==all(r==I for r in all11)
 return {'residuals':list(map(string,residues)),'all11_residuals':list(map(string,all11)),
         'relations_hold':all(r==I for r in all11),'head_order':len(elements([h,b])),
         'tail_order':len(elements([a,b])), 'images':{str(j):string(X[j]) for j in range(1,13)}}

def order20_certificate(record,b):
 h=tuple(map(int,record['images']['8']))
 assert len(elements([h]))==4
 # Find a short word in h,b giving a 5-cycle. Also retain its expression.
 words={I:[]};todo=[I];letters={'h':h,'b':b,'H':inv(h),'B':inv(b)}
 for value in todo:
  for name,y in letters.items():
   z=mul(value,y)
   if z not in words:words[z]=words[value]+[name];todo.append(z)
 five=next(x for x in todo if len(elements([x]))==5)
 k=next(k for k in (2,3) if conj(h,five)==power(five,k))
 r,s=next((r,s) for r in range(5) for s in range(4) if mul(power(five,r),power(h,s))==b)
 assert len({mul(power(five,r),power(h,s)) for r in range(5) for s in range(4)})==20
 return {'p':string(five),'p_word_in_h_b':words[five],'h':string(h),
         'h_p_h_inverse_is_p_to':k,'b_equals_p_to_r_times_h_to_s':[r,s]}

rows=[];successes=[]
for i,j in [(1,1),(1,2),(2,1)]:
 a,b=power(g,i),power(g,j)
 us=[u for u in permutations(I) if u[0]==1 and
     ((i==1 and power(u,4)==I and power(u,2)!=I) or
      (i==2 and power(u,2)==I and all(u[k]!=k+1 for k in range(1,5))))]
 assert len(us)==(6 if i==1 else 3)
 for u in us:
  row={'ij':[i,j],'a':string(a),'b':string(b),'u':string(u)}
  for reverse in [False,True]:
   name='reverse' if reverse else 'original';record=calculate(a,b,u,reverse);row[name]=record
   if record['relations_hold']:
    assert record['tail_order']==4 and record['head_order']==20
    cert=order20_certificate(record,b)
    successes.append({'orientation':name,'ij':[i,j],'u':string(u),'images':record['images'],'order20_certificate':cert})
   else:assert record['residuals'][0]!='12345'
  rows.append(row)
counts={name:sum(s['orientation']==name for s in successes) for name in ['original','reverse']}
assert len(rows)==15 and counts=={'original':1,'reverse':3}
output={'rows':rows,'successes':successes,'counts':counts,
 'checks':['All 15 normalized cases','Each of 11 original relators in both orientations',
           'Equivalence with both reduced equations','Explicit order-20 subgroup certificates']}
Path(__file__).with_suffix('.json').write_text(json.dumps(output,indent=2)+'\n')
print(json.dumps({'counts':counts,'successes':[{k:s[k] for k in ['orientation','ij','u','order20_certificate']} for s in successes]},indent=2))
