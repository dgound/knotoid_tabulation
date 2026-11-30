#!/usr/bin/env python3
"""Independent source-to-Wirtinger and reversal audit; standard library only.

No import from earlier diagram, presentation or elimination implementations.
Products are written left to right as group words. Checks reversal by an
explicit generator-inversion isomorphism, rather than comparing counts.
"""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent


def inverse(w): return [-a for a in reversed(w)]
def free(w):
    out=[]
    for a in w:
        if out and out[-1]==-a: out.pop()
        else: out.append(a)
    return out

def cyclic(w):
    w=free(w)
    while len(w)>1 and w[0]==-w[-1]: w=w[1:-1]
    if not w: return ()
    return min(tuple(v[k:]+v[:k]) for v in (w,inverse(w)) for k in range(len(v)))

def source_regions(word, signs):
    # Arc ends (i,0) and (i,1) at initial/terminal vertices.
    # Counterclockwise order uses det(over tangent,under tangent) as sign.
    rotation=[[(0,0)],[(len(word),1)]]
    for label,s in enumerate(signs,1):
        over=word.index(label); under=word.index(-label)
        oi,oo=(over,1),(over+1,0); ui,uo=(under,1),(under+1,0)
        rotation.append([oo,uo,oi,ui] if s=='+' else [oo,ui,oi,uo])
    successor={c[i]:c[(i+1)%len(c)] for c in rotation for i in range(len(c))}
    remaining=set(successor); regions=[]; region_of={}
    while remaining:
        start=min(remaining); a=start; region=[]
        while a not in region_of:
            region_of[a]=len(regions);remaining.remove(a);region.append(a)
            a=successor[a[0],1-a[1]]
        assert a==start
        regions.append(region)
    assert len(regions)==len(signs)+1
    return regions,region_of

def convert(word, signs, path):
    regions,face=source_regions(word,signs)
    current=face[0,0]; insert={}; upper=[];lower=[];new_signs=signs; steps=[]
    for j,arc in enumerate(path):
        upper_label=len(signs)+2*j+1;lower_label=upper_label+1
        right,left=face[arc,0],face[arc,1]
        assert right!=left and current in (right,left)
        delta=1 if current==right else -1
        destination=left if delta==1 else right
        visits=[-upper_label,lower_label] if delta==1 else [lower_label,-upper_label]
        insert[arc]=visits;upper.append(upper_label);lower.append(-lower_label)
        new_signs+= '-+' if delta==1 else '+-'
        steps.append({'arc':arc,'delta':delta,'from':sorted({i for i,e in regions[current]}),
                      'to':sorted({i for i,e in regions[destination]}),'inserted':visits})
        current=destination
    assert current==face[len(word),1]
    zero=[]
    for i in range(len(word)+1):
        zero+=insert.get(i,[])
        if i<len(word):zero.append(word[i])
    return [zero,upper,lower],new_signs,steps

def presentation(words,signs,reversed_vertices=False):
    # Edges ordered zero, plus, minus. Segment numbers change at underpasses.
    occurrence={};starts=[];ends=[];edge_gens=[];number=1
    for w in words:
        starts.append(number);gens=[number]
        for visit in w:
            item=occurrence.setdefault(abs(visit),{})
            if visit>0: item['over']=number
            else:
                item['incoming']=number;number+=1;gens.append(number)
                item['outgoing']=number
        ends.append(number);edge_gens.append(gens);number+=1
    relations=[]
    for label,sign in enumerate(signs,1):
        item=occurrence[label];o=item['over'];u=item['incoming'];v=item['outgoing']
        exponent=-1 if sign=='+' else 1
        relations.append([exponent*o,u,-exponent*o,-v])
    torder=[0,1,2] if reversed_vertices else [0,2,1]
    horder=[0,2,1] if reversed_vertices else [0,1,2]
    relations += [[starts[i] for i in torder],[-ends[i] for i in horder]]
    return relations,edge_gens

