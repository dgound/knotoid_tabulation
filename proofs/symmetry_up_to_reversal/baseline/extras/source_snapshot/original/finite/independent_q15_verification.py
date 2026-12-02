#!/usr/bin/env python3
"""Independent GAC/MRV verification of two q15 boundary-color counts."""
from __future__ import annotations
import hashlib, importlib.util, itertools, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
INV = ROOT / "invariants"
DATA = Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
THETA = Path('/Users/dimos/Documents/GitHub/knotoid_classification_code/tools/unresolved_obstructions/theta_groups.py')
Q15 = HERE / 'q15_c3.json'
OUT = HERE / 'independent_q15_verification.json'

spec = importlib.util.spec_from_file_location('theta_groups_independent_geometry', THETA)
theta = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = theta
spec.loader.exec_module(theta)

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def compose(a,b): return tuple(a[b[i]] for i in range(len(a)))
def invperm(a):
    out=[0]*len(a)
    for i,j in enumerate(a): out[j]=i
    return tuple(out)
def cycle_from(cyc,n=5):
    p=list(range(n))
    for i,x in enumerate(cyc): p[x]=cyc[(i+1)%len(cyc)]
    return tuple(p)
def cycle_type(p):
    seen=set(); sizes=[]
    for i in range(len(p)):
        if i in seen: continue
        j=i;k=0
        while j not in seen: seen.add(j);j=p[j];k+=1
        sizes.append(k)
    return sorted(sizes,reverse=True)

def algebra():
    group=list(itertools.permutations(range(5)))
    elems=sorted(p for p in group if cycle_type(p)==[2,2,1])
    index={p:i for i,p in enumerate(elems)}
    inv={p:invperm(p) for p in group}
    table=[[index[compose(inv[y],compose(x,y))] for y in elems] for x in elems]
    inverse=[[0]*len(elems) for _ in elems]
    for x in range(len(elems)):
        for y in range(len(elems)): inverse[table[x][y]][y]=x
    c=cycle_from((0,1,2)); ci=inv[c]
    f=[index[compose(ci,compose(x,c))] for x in elems]
    fi=[0]*len(f)
    for i,v in enumerate(f): fi[v]=i
    assert len(elems)==15 and len(set(f))==15
    return elems,table,inverse,f,fi

class Constraint:
    __slots__=('scope','tuples')
    def __init__(self,scope,tuples):
        self.scope=tuple(scope)
        # A table row must assign identical values to repeated variables.
        keep=[]
        for row in tuples:
            assigned={};ok=True
            for var,val in zip(self.scope,row):
                if var in assigned and assigned[var]!=val: ok=False;break
                assigned[var]=val
            if ok: keep.append(tuple(row))
        self.tuples=tuple(keep)

def propagate(domains,constraints):
    changed=True
    while changed:
        changed=False
        for con in constraints:
            supported=[set() for _ in con.scope]
            anyrow=False
            for row in con.tuples:
                if all(row[i] in domains[var] for i,var in enumerate(con.scope)):
                    anyrow=True
                    for i,val in enumerate(row): supported[i].add(val)
            if not anyrow: return False
            for i,var in enumerate(con.scope):
                narrowed=domains[var] & supported[i]
                if not narrowed: return False
                if narrowed != domains[var]: domains[var]=narrowed;changed=True
    return True

def solve(gc,boundary,alg):
    word=list(gc['visits']); signs=[(1 if s=='+' else -1) if isinstance(s,str) else int(s) for s in gc['signs']]
    ext=list(gc['exterior']); n=len(signs); qsize=15
    faces,face_of=theta.source_regions(word, ''.join('+' if s>0 else '-' for s in signs))
    extset=set(ext)
    exterior=[i for i,face in enumerate(faces) if {arc for arc,_side in face}==extset]
    if len(exterior)!=1: raise AssertionError((gc, exterior, faces))
    ext_region=exterior[0]
    tail=face_of[(0,0)]; head=face_of[(len(word),1)]
    elems,table,qinv,f,fi=alg
    # F positive: (under-in, over-in) -> (under-out, over-out).
    F={(x,y):(f[table[x][fi[y]]],fi[y]) for x in range(qsize) for y in range(qsize)}
    # Its exact inverse, independently tabulated by reversing F's table.
    Finv={out:inp for inp,out in F.items()}
    assert len(Finv)==qsize*qsize
    crossing_constraints=[]
    over={};under={}
    for pos,v in enumerate(word): (over if v>0 else under)[abs(v)]=pos
    for label in range(1,n+1):
        oi=over[label];ui=under[label]
        scope=(ui,oi,ui+1,oi+1)
        local=F if signs[label-1]>0 else Finv
        rows=((x,y,*local[(x,y)]) for x in range(qsize) for y in range(qsize))
        crossing_constraints.append(Constraint(scope,rows))
    region_rows=((r,a,f[table[r][a]]) for r in range(qsize) for a in range(qsize))
    region_table=tuple(region_rows)
    region_constraints=[]
    for arc in range(2*n+1):
        right=face_of[(arc,0)];left=face_of[(arc,1)]
        region_constraints.append(Constraint((2*n+1+right,arc,2*n+1+left),region_table))
    constraints=crossing_constraints+region_constraints
    arc_vars=set(range(2*n+1)); region_vars={v for con in region_constraints for v in con.scope if v>=2*n+1}
    assert arc_vars.isdisjoint(region_vars) and region_vars==set(range(2*n+1,2*n+1+len(faces)))
    domains=[set(range(qsize)) for _ in range((2*n+1)+len(faces))]
    b_ext,b_tail,b_arc0,b_head,b_last=boundary
    fixed={2*n+1+ext_region:b_ext,2*n+1+tail:b_tail,2*n+1+head:b_head}
    if b_arc0 is not None: fixed[0]=b_arc0
    if b_last is not None: fixed[2*n]=b_last
    for var,val in fixed.items(): domains[var]={val}
    solutions=[];nodes=0
    def visit(ds):
        nonlocal nodes
        nodes+=1
        if not propagate(ds,constraints): return
        undecided=[i for i,d in enumerate(ds) if len(d)>1]
        if not undecided:
            sol=tuple(next(iter(d)) for d in ds); solutions.append(sol);return
        var=min(undecided,key=lambda i:(len(ds[i]),i))
        for val in sorted(ds[var]):
            child=[set(d) for d in ds];child[var]={val};visit(child)
    visit(domains)
    # Re-evaluate each reported assignment against the original equations.
    checks=[]
    for sol in solutions:
        arcs=sol[:2*n+1];regions=sol[2*n+1:]
        crossing_ok=True
        for label in range(1,n+1):
            oi=over[label];ui=under[label];inp=(arcs[ui],arcs[oi])
            expected=F[inp] if signs[label-1]>0 else Finv[inp]
            crossing_ok &= expected==(arcs[ui+1],arcs[oi+1])
        region_ok=True
        for arc in range(2*n+1):
            r=regions[face_of[(arc,0)]];left=regions[face_of[(arc,1)]]
            region_ok &= left==f[table[r][arcs[arc]]]
        got=(regions[ext_region],regions[tail],arcs[0],regions[head],arcs[-1])
        projected=(regions[ext_region],regions[tail],regions[head])
        expected_boundary=(b_ext,b_tail,b_arc0,b_head,b_last)
        boundary_ok=(got[0]==b_ext and got[1]==b_tail and got[3]==b_head and (b_arc0 is None or got[2]==b_arc0) and (b_last is None or got[4]==b_last))
        checks.append({'boundary_recomputed':list(got),'region_projection_recomputed':list(projected),'boundary_matches':boundary_ok,'crossing_equations':bool(crossing_ok),'region_equations':bool(region_ok),'arc_colors':list(arcs),'region_colors':list(regions)})
        assert crossing_ok and region_ok and boundary_ok
    return {'count':len(solutions),'solutions':checks,'search_nodes':nodes,'constraint_count':len(constraints),'crossing_constraint_count':len(crossing_constraints),'region_constraint_count':len(region_constraints),'face_count':len(faces),'exterior_region_index':ext_region,'tail_region_index':tail,'head_region_index':head}

def main():
    qmeta=json.loads(Q15.read_text()); alg=algebra(); cases=[]
    boundary_sets={'regions_and_endpoint_arcs':(0,3,6,3,6),'regions_only':(0,3,None,3,None)}
    expected={
      'regions_and_endpoint_arcs':{'5_542':{'original':2,'rotation':0},'5_575':{'original':0,'rotation':2}},
      'regions_only':{'5_542':{'original':2,'rotation':0},'5_575':{'original':0,'rotation':2}},
    }
    for row in qmeta['rows']:
        ident=row['id']
        for boundary_name,boundary in boundary_sets.items():
            for name,key in [('original','source_gc'),('rotation','rotation_gc')]:
                st=time.monotonic();result=solve(row[key],boundary,alg)
                cases.append({'id':ident,'diagram':name,'boundary_profile':boundary_name,'gauss_code':row[key],'fixed_boundary_tuple':list(boundary),'elapsed_seconds':round(time.monotonic()-st,6),**result})
    got={}
    for boundary_name in boundary_sets:
        got[boundary_name]={ident:{d:next(c['count'] for c in cases if c['id']==ident and c['diagram']==d and c['boundary_profile']==boundary_name) for d in ('original','rotation')} for ident in expected[boundary_name]}
        assert got[boundary_name]==expected[boundary_name],(got[boundary_name],expected[boundary_name])
    out={'schema':'independent-q15-gac-mrv-verification-v1','meaning':'Exact finite CSP counts for fixed boundary profiles; independent GAC/MRV enumeration, with every solution rechecked in crossing and region equations. Equal invariant profiles are not an equivalence proof.','sources':{'q15_profile_json':str(Q15),'q15_profile_sha256':sha(Q15),'source_planar_dataset':str(DATA),'source_planar_dataset_sha256':sha(DATA),'independent_region_geometry':str(THETA),'independent_region_geometry_sha256':sha(THETA),'source_geometry_function':'theta_groups.source_regions','prior_screen_script':str(ROOT/'symmetry_recomputation_20261201/remaining_analysis/finite_residuals/screen_two_diagrams.py'),'prior_engine_sha256':qmeta['engine_sha256']},'algebra':{'carrier':'S5 double transpositions, sorted lexicographically as 0-based permutation tuples','carrier_elements':[list(p) for p in alg[0]],'conjugation_quandle':'x ▷ y = y^-1 x y','automorphism':'f(x)=c^-1 x c for c=(0 1 2), corresponding to (123)','f_image_indices':list(alg[3]),'positive_crossing_map':'F(x,y)=(f(x ▷ f^-1(y)), f^-1(y))','negative_crossing_map':'independently tabulated inverse F^-1','region_rule':'Rright,arc,Rleft with Rleft=f(Rright ▷ arc)'},'solver':{'variables':'one variable per each 11 arcs followed by one per each 6 regions','constraints':'five allowed crossing tables and eleven allowed region-action tables; each table has at most 225 rows','propagation':'generalized arc consistency until fixed point; repeated-variable table rows are prefiltered for equality; deterministic MRV branching','boundary_tuple_order':['exterior region','tail-tip region','arc 0 (optional)','head-tip region','last arc (optional)'],'boundary_profiles':{name:list(vals) for name,vals in boundary_sets.items()},'solutions_rechecked':True},'expected_profile_counts':expected,'independent_counts':got,'cases':cases}
    OUT.write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({'output':str(OUT),'sha256':sha(OUT),'counts':got,'nodes':{f"{x['id']}:{x['boundary_profile']}:{x['diagram']}":x['search_nodes'] for x in cases},'seconds':{f"{x['id']}:{x['boundary_profile']}:{x['diagram']}":x['elapsed_seconds'] for x in cases}},indent=2))
if __name__=='__main__':main()
