"""Root checks: positive prime diagrams, and genus-sharp irreducible Alexander polynomials."""
import json
import math
import sys
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path
from endpoint_refs import refs_for, verified_endpoint_map, verified_nondivisible_names
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))


HERE=Path(__file__).resolve().parent
AUDIT=PACKAGE/'scripts/audit'
sys.path[:0]=[str(HERE),str(AUDIT/'height_closure')]
from verify_lift_proofs import reconstruct, load, key, require_limits, closed_faces
from verify_closures import normalized_bracket


def prime_projection(w,s):
    n=len(s)
    assert len(closed_faces(w,s))==n+2
    edges=[(abs(a),abs(b)) for a,b in zip(w,w[1:]+w[:1])]
    assert all(a!=b for a,b in edges)
    for size in range(1,n):
        for subset in map(set,combinations(range(1,n+1),size)):
            assert sum((a in subset)!=(b in subset) for a,b in edges)>=4


def integer_fox(w,s,t):
    n=len(s)
    incoming,outgoing,over={}, {}, {}
    active=n-1
    for v in w:
        if v<0:
            incoming[-v]=active
            active=(active+1)%n
            outgoing[-v]=active
        else:
            over[v]=active
    m=[[0]*n for _ in range(n)]
    for c,sign in enumerate(s,1):
        m[c-1][over[c]]+=1-t
        m[c-1][incoming[c]]+=t if sign==1 else -1
        m[c-1][outgoing[c]]+=-1 if sign==1 else t
    return [r[:-1] for r in m[:-1]]


def determinant_integer(matrix):
    # Fraction-free elimination, independent of the discovery subset DP.
    a=[r[:] for r in matrix]
    n=len(a)
    prev,sgn=1,1
    for k in range(n-1):
        pivot=next((r for r in range(k,n) if a[r][k]),None)
        if pivot is None:return 0
        if pivot!=k:
            a[k],a[pivot]=a[pivot],a[k]
            sgn=-sgn
        p=a[k][k]
        for i in range(k+1,n):
            for j in range(k+1,n):
                numerator=p*a[i][j]-a[i][k]*a[k][j]
                assert numerator%prev==0
                a[i][j]=numerator//prev
            a[i][k]=0
        prev=p
    return sgn*a[-1][-1] if n else 1


def seifert_genus(w,s):
    # Glue arc components through oriented smoothings using a separate DSU.
    L=len(w)
    parent=list(range(L))
    def root(x):
        while parent[x]!=x:
            x=parent[x]
        return x
    def join(a,b):parent[root(a)]=root(b)
    for c in range(1,len(s)+1):
        a,b=w.index(c),w.index(-c)
        join(a,(b+1)%L)
        join(b,(a+1)%L)
    circles=len({root(a) for a in range(L)})
    assert (len(s)-circles+1)%2==0
    return (len(s)-circles+1)//2


def irreducible_over_f2(q):
    # Exhaustive trial of all monic possible factors, independent of Rabin.
    degree=max(q)
    f=sum((c%2)<<e for e,c in q.items())
    assert f.bit_length()-1==degree
    for d in range(1,degree//2+1):
        for low in range(1<<d):
            divisor=(1<<d)|low
            remainder=f
            while remainder and remainder.bit_length()>=divisor.bit_length():
                remainder^=divisor<<(remainder.bit_length()-divisor.bit_length())
            assert remainder, ('reducible mod2',q,divisor)


def main():
    caps=require_limits()
    original={r['name']:r for r in load(AUDIT/'invariant_products/independent_divisibility.json')['results']}
    entries={r['name']:r for r in load(HERE/'lift_screen.json')['entries']}
    rebuilt={name:reconstruct(entry,key(original[name]['catalog_exact_code'])) for name,entry in entries.items()}
    positive=[]
    for name,(w,s) in rebuilt.items():
        if len(set(s))!=1:continue
        prime_projection(w,s)
        bracket=normalized_bracket(w,s)
        assert bracket!={0:1}
        positive.append(name)
    assert set(positive)=={'4_7','5_18','5_21','5_22','5_814'}
    # Only the two new, mixed-sign cases need this second criterion.
    alex=[]
    records={r['name']:r for r in load(HERE/'alexander_genus_screen.json')['records']}
    checks=[]
    for name in ('5_24','5_891'):
        w,s=rebuilt[name]
        r=records[name]
        assert tuple(r['word'])==w
        assert tuple(1 if c=='+' else -1 for c in r['crossing_signs'])==s
        raw={int(e):int(c) for e,c in r['alexander_determinant_raw'].items()}
        assert raw and min(raw)>=0 and max(raw)<=len(s)-1
        for t in range(len(s)+1):
            assert determinant_integer(integer_fox(w,s,t))==sum(c*t**e for e,c in raw.items())
        low=min(raw)
        leading=1 if raw[max(raw)]>0 else -1
        q={e-low:leading*c for e,c in raw.items()}
        assert math.gcd(*q.values())==1 and abs(sum(q.values()))==1
        d=max(q)
        assert all(q.get(e,0)==q.get(d-e,0) for e in range(d+1))
        g=seifert_genus(w,s)
        assert d>0 and d==2*g
        irreducible_over_f2(q)
        alex.append(name)
        checks.append({'name':name,'genus':g,'alexander':q,'irreducibility':'all monic possible factors over F2 tried; none divides',
                       'determinant_verification':'integer Fox minors at n+1 distinct values, sufficient for degree at most n-1'})
    verified=set(positive+alex)
    earlier=load(HERE/'verified_lift_proofs.json')
    pending=set(earlier['remaining_names'])
    endpoint_refs=verified_endpoint_map()
    fresh_nondivisible=verified_nondivisible_names()
    additional=set(verified)
    endpoint_transfers={}
    for name in pending-additional:
        r=original[name]
        refs=refs_for(name,r['endpoint_catalog_names_for_normal_component'],endpoint_refs)
        if refs & verified:
            assert name in fresh_nondivisible
            additional.add(name)
            endpoint_transfers[name]=sorted(refs & verified)
    assert additional<=pending
    result={'verified':True,'positive_or_negative_prime_lift_references':positive,
            'genus_sharp_irreducible_alexander_references':alex,'alexander_checks':checks,
            'additional_planar_prime_names':sorted(additional),'remaining_names':sorted(pending-additional),
            'endpoint_reference_transfers':endpoint_transfers,
            'counts':{'previously_covered':earlier['counts']['total_covered'],'additional':len(additional),
                      'total_covered':earlier['counts']['total_covered']+len(additional),'remaining':len(pending-additional)},
            'resource_limits':caps,
            'theorems':['Ozawa, Closed incompressible surfaces in the complements of positive knots, Theorem 1.4',
                        'Calcut--Metcalf-Burton (2016), Main Theorem',
                        'Alexander multiplication and genus additivity, with degree bound and explicit Seifert surface'],
            'scope':'No polynomial alone is used to identify a knot or to prove primeness. The Alexander criterion additionally uses sharp genus.'}
    (HERE/'verified_positive_alexander.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['counts'],sort_keys=True))


if __name__=='__main__':main()
