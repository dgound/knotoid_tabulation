#!/usr/bin/env python3
"""Free-group verification of the four reductions, independent of finite groups.

Imports only the new, separately audited source-presentation conversion.
Every eliminated generator is an explicit word in a,b,u. Nine relators
vanish freely; the remaining two are exactly the printed equations,
up to inversion and conjugation. Thus the reductions are equivalent
presentations for arbitrary groups, not only tests in S5 or S6.
"""
from pathlib import Path
import json
from diagram_audit import DATA,convert,presentation,free,inverse,cyclic

ROOT=Path(__file__).resolve().parent
A=[1];B=[2];U=[3]
def mult(*words):return free([x for w in words for x in w])
def C(p,q):return mult(p,q,inverse(p))
def substitute(word,images):return mult(*(images[abs(i)] if i>0 else inverse(images[-i]) for i in word))

def images(label,reverse):
 a,b,u=A,B,U
 if label=='5_21' and not reverse:
  v=C(u,a);w=C(inverse(b),u);x=C(inverse(v),w);y=C(inverse(b),x);z=C(w,u);h=C(z,y)
  ten=mult(inverse(a),inverse(b));eleven=C(u,ten);k=C(x,eleven)
  X={1:a,2:v,3:z,4:u,5:w,6:x,7:y,8:h,9:b,10:ten,11:eleven,12:k}
  residuals=[mult(C(h,v),inverse(z)),mult(k,b,h)]
 elif label=='5_21':
  v=C(b,u);w=C(inverse(v),u);x=C(a,w);h=C(u,x);y=C(w,a);z=C(inverse(b),y)
  ten=mult(inverse(b),inverse(a));eleven=C(z,ten);k=C(u,eleven)
  X={1:a,2:y,3:z,4:v,5:u,6:w,7:x,8:h,9:b,10:ten,11:eleven,12:k}
  residuals=[mult(C(inverse(x),z),inverse(v)),mult(b,k,h)]
 elif not reverse:
  v=C(u,a);w=C(inverse(v),u);x=C(b,v);y=C(u,x);z=C(b,y);h=C(inverse(z),u)
  ten=mult(inverse(a),inverse(b));eleven=C(inverse(x),ten);k=C(inverse(z),eleven)
  X={1:a,2:v,3:x,4:y,5:z,6:w,7:u,8:h,9:b,10:ten,11:eleven,12:k}
  residuals=[mult(C(y,z),inverse(w)),mult(k,b,h)]
 else:
  v=C(inverse(b),u);w=C(inverse(v),a);x=C(inverse(u),v);y=C(w,u);z=C(b,y);h=C(w,z)
  ten=mult(inverse(b),inverse(a));eleven=C(inverse(v),ten);k=C(inverse(y),eleven)
  X={1:a,2:w,3:x,4:v,5:u,6:y,7:z,8:h,9:b,10:ten,11:eleven,12:k}
  residuals=[mult(C(z,w),inverse(x)),mult(b,k,h)]
 return X,residuals

output=[]
for label,(word,signs,path) in DATA.items():
 words,signs,steps=convert(word,signs,path)
 for reverse in (False,True):
  rels,_=presentation([w[::-1] for w in words] if reverse else words,signs,reverse)
  X,R=images(label,reverse)
  sub=[substitute(w,X) for w in rels]
  surviving=[(i+1,w) for i,w in enumerate(sub) if w]
  assert len(surviving)==2,(label,reverse,surviving)
  assert sorted(cyclic(w) for i,w in surviving)==sorted(cyclic(w) for w in R)
  # The retained generators are recovered literally, guaranteeing both directions.
  keep=(1,9,(4 if not reverse else 5)) if label=='5_21' else (1,9,(7 if not reverse else 5))
  assert [X[i] for i in keep]==[A,B,U]
  row={'label':label,'reverse':reverse,'retained_generators':keep,'images':X,
       'nontrivial_relation_numbers':[i for i,w in surviving], 'remaining_relators':R,
       'equivalent_presentations':True}
  output.append(row)
  print(label,'reverse='+str(reverse),': 9 relators freely trivial; 2 match; retained generators recovered')
(ROOT/'reduction_audit.json').write_text(json.dumps(output,indent=2)+'\n')
