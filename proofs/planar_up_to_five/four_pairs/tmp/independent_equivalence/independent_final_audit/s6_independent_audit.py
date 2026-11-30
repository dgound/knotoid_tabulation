#!/usr/bin/env python3
"""Independent S6 audit of the 5_21 vertex systems.

Permutation tuples are implemented here from scratch; this file imports no
project solver or presentation code.
"""
from itertools import permutations
from pathlib import Path
import json

ONE = (1, 2, 3, 4, 5, 6)
A = (2, 3, 1, 4, 5, 6)          # (123)
B = (2, 1, 3, 5, 6, 4)          # (12)(456)
C = (1, 2, 3, 5, 6, 4)          # (456)

def compose(p, q):
    return tuple(p[q[i]-1] for i in range(6))
def inverse(p):
    out = [0]*6
    for i, v in enumerate(p, 1): out[v-1] = i
    return tuple(out)
def conjugate(p, q): return compose(compose(p, q), inverse(p))
def order_subgroup(*gens):
    seen, todo = {ONE}, [ONE]
    while todo:
        x = todo.pop()
        for g in gens:
            y = compose(x, g)
            if y not in seen: seen.add(y); todo.append(y)
    return len(seen)
def cycletype3(p): return sum(x != y for x,y in zip(p, ONE)) == 3 and compose(compose(p,p),p) == ONE

def original(u):
    # x4=u, then solve the displayed crossing relations in PAIR_5_21_HAND_PROOF.
    x2 = conjugate(u, A); x5 = conjugate(inverse(B), u)
    x6 = conjugate(inverse(x2), x5); x7 = conjugate(inverse(B), x6)
    x3 = conjugate(x5, u); x8 = conjugate(x3, x7)
    x12 = conjugate(x6, conjugate(u, compose(inverse(A), inverse(B))))
    res1=compose(conjugate(x8,x2),inverse(x3)); res2=compose(compose(compose(x12,B),x8),ONE)
    x10=compose(inverse(A),inverse(B)); x11=conjugate(u,x10)
    allok=all([x2==conjugate(u,A),x6==conjugate(inverse(x2),x5),x3==conjugate(x8,x2),x8==conjugate(x3,x7),u==conjugate(inverse(x5),x3),x5==conjugate(inverse(B),u),x11==conjugate(u,x10),x7==conjugate(inverse(B),x6),x12==conjugate(x6,x11),compose(compose(A,x10),B)==ONE,compose(compose(x12,B),x8)==ONE])
    return (res1==ONE and res2==ONE), allok, x8, order_subgroup(x8,B), {"x1":A,"x2":x2,"x3":x3,"x4":u,"x5":x5,"x6":x6,"x7":x7,"x8":x8,"x9":B,"x10":x10,"x11":x11,"x12":x12}, (res1,res2)

def reverse(u):
    # x5=u, solve the reversed relations.
    x4 = conjugate(B, u); x6 = conjugate(inverse(x4), u)
    x7 = conjugate(A, x6); x8 = conjugate(u, x7)
    x2 = conjugate(x6, A); x3 = conjugate(inverse(B), x2)
    x12 = conjugate(u, conjugate(x3, compose(inverse(B), inverse(A))))
    res1=compose(conjugate(inverse(x7),x3),inverse(x4)); res2=compose(compose(compose(B,x12),x8),ONE)
    x10=compose(inverse(B),inverse(A)); x11=conjugate(x3,x10)
    allok=all([x8==conjugate(u,x7),x4==conjugate(inverse(x7),x3),x7==conjugate(A,x6),x2==conjugate(x6,A),x6==conjugate(inverse(x4),u),u==conjugate(inverse(B),x4),x12==conjugate(u,x11),x3==conjugate(inverse(B),x2),x11==conjugate(x3,x10),compose(compose(A,B),x10)==ONE,compose(compose(B,x12),x8)==ONE])
    return (res1==ONE and res2==ONE), allok, x8, order_subgroup(x8,B), {"x1":A,"x2":x2,"x3":x3,"x4":x4,"x5":u,"x6":x6,"x7":x7,"x8":x8,"x9":B,"x10":x10,"x11":x11,"x12":x12}, (res1,res2)

def fmt(p): return ''.join(map(str,p))
def main():
    all3 = [p for p in permutations(ONE) if cycletype3(p)]
    mixed = [p for p in all3 if any(p[i] != i+1 for i in range(3)) and any(p[i] != i+1 for i in range(3,6))]
    reps = sorted({min(u, conjugate(C,u), conjugate(compose(C,C),u)) for u in mixed})
    rows=[]
    for u in reps:
        o=original(u); r=reverse(u)
        assert o[0]==o[1] and r[0]==r[1]
        rows.append({"u":fmt(u), "original": {"relations":o[0],"all11_relations":o[1],"residuals":[fmt(o[5][0]),fmt(o[5][1])],"head":fmt(o[2]),"head_order":o[3],"images":{k:fmt(v) for k,v in o[4].items()}}, "reverse": {"relations":r[0],"all11_relations":r[1],"residuals":[fmt(r[5][0]),fmt(r[5][1])],"head":fmt(r[2]),"head_order":r[3],"images":{k:fmt(v) for k,v in r[4].items()}}})
    block=[p for p in all3 if p not in mixed]
    assert all(original(u)[0]==original(u)[1] and reverse(u)[0]==reverse(u)[1] for u in block)
    block_checks=[{"u":fmt(u),"original_relations":original(u)[0],"reverse_relations":reverse(u)[0]} for u in block]
    assert len(all3)==40 and len(mixed)==36 and len(reps)==12
    assert sum(x['original']['relations'] and x['original']['head_order']==24 for x in rows)==1
    assert not any(x['reverse']['relations'] and x['reverse']['head_order']==24 for x in rows)
    assert not any((x['original_relations'] and original(tuple(map(int,x['u'])))[3]==24) or (x['reverse_relations'] and reverse(tuple(map(int,x['u'])))[3]==24) for x in block_checks)
    out=Path(__file__).with_name('s6_independent_audit.json')
    out.write_text(json.dumps({"counts":{"all_single_3_cycles":len(all3),"mixed":len(mixed),"representatives":len(reps),"block_preserving":len(block)},"rows":rows,"block_checks":block_checks},indent=2)+'\n')
    print(json.dumps({"counts":[len(all3),len(mixed),len(reps),len(block)],"original_success":[x['u'] for x in rows if x['original']['relations'] and x['original']['head_order']==24],"reverse_success":[x['u'] for x in rows if x['reverse']['relations'] and x['reverse']['head_order']==24]}))
if __name__=='__main__': main()
