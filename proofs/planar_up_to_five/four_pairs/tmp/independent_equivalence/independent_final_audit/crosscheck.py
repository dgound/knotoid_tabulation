#!/usr/bin/env python3
"""Compare independent permutation outputs to the free-group reconstruction.

Every image, both residuals, and every original relator is re-evaluated
using this implementation. Inputs are produced by the other audit scripts.
"""
import json
from pathlib import Path
P=Path(__file__).resolve().parent
load=lambda f:json.loads((P/f).read_text())
def mul(a,b):return tuple(a[x-1] for x in b)
def inv(a):return tuple(a.index(x)+1 for x in range(1,len(a)+1))
def evaluate(word,assignment,n):
 r=tuple(range(1,n+1))
 for letter in word:
  v=assignment[abs(letter)];r=mul(r,v if letter>0 else inv(v))
 return r
def perm(s):return tuple(map(int,s))
reductions=load('reduction_audit.json');diagrams=load('diagram_audit.json');checked=0
for n,label,file in [(6,'5_21','s6_independent_audit.json'),(5,'5_24','s5_independent_audit.json')]:
 evidence=load(file)
 for row in evidence['rows']:
  a=perm('231456') if n==6 else perm(row['a']);b=perm('213564') if n==6 else perm(row['b'])
  U={1:a,2:b,3:perm(row['u'])}
  for reverse in (False,True):
   name='reverse' if reverse else 'original';actual=row[name]
   reduction=next(r for r in reductions if r['label']==label and r['reverse']==reverse)
   X={int(j):evaluate(w,U,n) for j,w in reduction['images'].items()}
   recorded={int(j.removeprefix('x')):perm(v) for j,v in actual['images'].items()}
   assert X==recorded,(label,row['u'],name,'image mismatch')
   residuals=[evaluate(w,U,n) for w in reduction['remaining_relators']]
   assert residuals==list(map(perm,actual['residuals']))
   relators=next(d for d in diagrams if d['label']==label)['relators'][int(reverse)]
   evaluated=[evaluate(w,X,n) for w in relators]
   ok=all(w==tuple(range(1,n+1)) for w in evaluated)
   assert ok==actual['relations' if n==6 else 'relations_hold']
   checked+=1
assert checked==54
print('PASS: 54 assignments, 648 reconstructed generator images, 594 original relators.')
(P/'crosscheck.json').write_text(json.dumps({'assignments':checked,'generator_images':checked*12,'relators':checked*11,'all_pass':True},indent=2)+'\n')
