#!/usr/bin/env python3
"""Independent affine equations; legacy solver used only in optional comparison."""
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'biquandle_certificates/tools'))
from conversion_audit import PUBLISHED, rotation_faces

def affine_solve(rows, n, q):
    rows = [[x % q for x in r] for r in rows]
    pivots = []
    for j in range(n):
        k = next((k for k in range(len(pivots), len(rows)) if rows[k][j]), None)
        if k is None:
            continue
        p = len(pivots)
        rows[p], rows[k] = rows[k], rows[p]
        z = pow(rows[p][j], -1, q)
        rows[p] = [x*z % q for x in rows[p]]
        for k in range(len(rows)):
            if k != p:
                z = rows[k][j]
                rows[k] = [(x-z*y) % q for x,y in zip(rows[k], rows[p])]
        pivots.append(j)
    if any(not any(r[:n]) and r[n] for r in rows):
        return None
    point = [0]*n
    for k,j in enumerate(pivots):
        point[j] = rows[k][n]
    basis = []
    for j in range(n):
        if j in pivots:
            continue
        v = [0]*n
        v[j] = 1
        for k,p in enumerate(pivots):
            v[p] = -rows[k][j] % q
        basis.append(v)
    return point, basis

def solve_record(word, signs, exterior, q):
    _, faces = rotation_faces(word, signs)
    face_of = {d:i for i,f in enumerate(faces) for d in f}
    arcs = len(word)+1
    n = arcs+len(faces)
    equations = []
    def equation(terms, rhs=0):
        row = [0]*(n+1)
        for j,c in terms:
            row[j] += c
        row[n] = rhs
        equations.append(row)
    for c,s in enumerate(signs, 1):
        x, y = word.index(-c), word.index(c)
        if q == 3:
            equation([(x+1,1),(x,-1)], 1 if s=='+' else -1)
            equation([(y+1,1),(x,1),(y,1)], 1 if s=='+' else 2)
        else:
            equation([(x+1,1),(x,-4),(y,-(3 if s=='+' else 4))])
            equation([(y+1,1),(y,-(2 if s=='+' else 3))])
    for a in range(arcs):
        equation([(arcs+face_of[a,0],1),(arcs+face_of[a,1],1),(a,-1)])
    ext = next(i for i,f in enumerate(faces) if {a for a,_ in f}==set(exterior))
    projection = [arcs+ext,arcs+face_of[0,0],0,
                  arcs+face_of[arcs-1,1],arcs-1]
    solution = affine_solve(equations,n,q)
    counts = Counter()
    if solution is None:
        return {'point':None,'basis':[], 'tuples':[]}
    point,basis = solution
    for coefficients in itertools.product(range(q),repeat=len(basis)):
        v = [(point[j]+sum(t*b[j] for t,b in zip(coefficients,basis))) % q
             for j in range(n)]
        assert all((sum(a*x for a,x in zip(r[:n],v))-r[n]) % q==0 for r in equations)
        counts[tuple(v[j] for j in projection)] += 1
    return {'point':[point[j] for j in projection],
            'basis':[[b[j] for j in projection] for b in basis],
            'solution_dimension':len(basis),
            'tuples':[[list(t),m] for t,m in sorted(counts.items())]}

def main():
    results = []
    for i in range(0,12,2):
        label,code,sg,ext = PUBLISHED[i]
        base = {str(q):solve_record(list(map(int,code.split())),sg,
                                   list(map(int,ext.split())),q) for q in (3,5)}
        other,bcode,bsg,bext = PUBLISHED[i+1]
        comparisons = []
        for rev,mir,sym in itertools.product((False,True),repeat=3):
            w=list(map(int,bcode.split()));e=list(map(int,bext.split()));s=bsg
            if rev:
                w=w[::-1]; e=[len(w)-a for a in e]
            if mir:
                w=[-x for x in w]
            if mir!=sym:
                s=''.join('+' if x=='-' else '-' for x in s)
            name=('mir' if mir else '')+('sym' if sym else '')+('rev' if rev else '') or 'id'
            vals={str(q):solve_record(w,s,e,q) for q in (3,5)}
            comparisons.append({'involution':name,'word':w,'signs':s,'exterior':e,
                                'values':vals,'matches':{q:base[q]['tuples']==vals[q]['tuples'] for q in base}})
        results.append({'pair':[label,other],'base':base,'comparisons':comparisons})
        print(label, [c['involution'] for c in comparisons if all(c['matches'].values())])
    Path(__file__).with_suffix('.json').write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':
    main()
