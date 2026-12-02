#!/usr/bin/env python3
"""Exact generic-ray check of Nikonov's planar homotopy/extended H for six codes."""
from __future__ import annotations
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path('/Users/dimos/.codex/.chatgpt-projects/g-p-6ad59083a8288191a3e0030be6ef8694/symmetry_recomputation_20261201')
CATALOGUE = Path('/Users/dimos/Documents/GitHub/knotoid_tabulation/site/data/planar-through-5.json')
PLOT = Path('/Users/dimos/Documents/GitHub/knotoid_classification_code/tools/knotoid_plot')
IDS = ['5_487', '5_542', '5_562', '5_575', '5_875', '5_945']
RAYS = [(Fraction(sx), Fraction(sy)) for sx,sy in [(1,3),(1,-3),(-1,3),(-1,-3),(3,1),(3,-1),(-3,1),(-3,-1),(1,5),(1,-5),(-1,5),(-1,-5)]]
sys.path.insert(0, str(PLOT))
from model import Diagram
from layout import layout_diagram
sys.path.insert(0, str(ROOT / 'remaining_analysis' / 'homotopy_index'))
import homotopy_index

def digest(p: Path) -> str:
    return sha256(p.read_bytes()).hexdigest()
def det(a,b): return a[0]*b[1]-a[1]*b[0]
def reduce_word(word):
    out=[]
    for letter in word:
        if out and out[-1] == (letter[0], -letter[1]): out.pop()
        else: out.append(letter)
    return tuple(out)
def inverse(word): return tuple((g,-e) for g,e in reversed(word))
def psi(word): return tuple((g,-e) for g,e in word)
def fmt(word): return ''.join(g if e>0 else f'{g}^-1' for g,e in word) or '1'
def polynomial_text(poly):
    return {fmt(w): int(c) for w,c in sorted(poly.items()) if c}
def canonical_adx(word):
    """Unique representative of F2/Ad(x): x^k if pure x, else begins y^±."""
    word=reduce_word(word)
    if all(g=='x' for g,_ in word): return word
    initial_x=[]
    while word and word[0][0]=='x': initial_x.append(word[0]); word=word[1:]
    return tuple(reduce_word(word+tuple(initial_x)))
def exponent(word): return (sum(e for g,e in word if g=='x'), sum(e for g,e in word if g=='y'))
def add_term(poly, word, coeff):
    poly[word] += coeff
    poly[()] -= coeff

def calculate(name, diagram, layout, ray):
    points={a:[(Fraction(str(x)),Fraction(str(y))) for x,y in ps] for a,ps in layout.polylines.items()}
    tail,head=points[0][0],points[2*diagram.n][-1]
    ray=(Fraction(ray[0]),Fraction(ray[1]))
    if det((head[0]-tail[0],head[1]-tail[1]),ray)==0:
        return None
    events=[]
    for label,origin in [('x',tail),('y',head)]:
        for arc,pts in points.items():
            for j,(p,q) in enumerate(zip(pts,pts[1:])):
                seg=(q[0]-p[0],q[1]-p[1]); den=det(ray,seg)
                if den==0: continue
                d=(p[0]-origin[0],p[1]-origin[1])
                ray_t=det(d,seg)/den
                seg_t=det(d,ray)/den
                if ray_t>0 and 0<=seg_t<=1:
                    # Endpoint hits would make a cut nongeneric; reject and pick another ray.
                    if seg_t in (0,1): return None
                    events.append((arc,j,seg_t,(label,1 if den>0 else -1),ray_t))
    events.sort(key=lambda e:(e[0],e[1],e[2]))
    per_arc=defaultdict(list)
    for arc,j,t,letter,ray_t in events: per_arc[arc].append(letter)
    def along(first,last):
        return reduce_word([letter for arc in range(first,last+1) for letter in per_arc[arc]])
    raw_h=along(0,2*diagram.n)
    # Trivial relative type means raw_h=x^a y^b, the FP2 orbit of 1.
    k=0
    while k<len(raw_h) and raw_h[k][0]=='x': k+=1
    a=sum(e for _,e in raw_h[:k]); rest=raw_h[k:]
    if any(g!='y' for g,_ in rest):
        raise ValueError(f'{name}: computed nontrivial relative word {fmt(raw_h)}')
    b=sum(e for _,e in rest)
    # Tail twist -a conjugates all based loops by x^-a. Head twist only changes relative h.
    tail_twist=tuple(('x',-1) for _ in range(a)) if a>=0 else tuple(('x',1) for _ in range(-a))
    tail_twist_inv=inverse(tail_twist)
    raw_by_cross=[]
    ho,hu=defaultdict(int),defaultdict(int)
    abelian={'o':defaultdict(int),'u':defaultdict(int)}
    for c in range(1,diagram.n+1):
        i,j=[idx for idx,val in enumerate(diagram.code) if abs(val)==c]
        prefix=along(0,i)
        lobe=along(i+1,j)
        based=reduce_word(prefix+lobe+inverse(prefix))
        normalized=reduce_word(tail_twist+based+tail_twist_inv)
        early='o' if diagram.code[i]>0 else 'u'
        crossing_sign=diagram.signs[c-1]
        target=ho if early=='o' else hu
        add_term(target, normalized, crossing_sign)
        abel=exponent(based)
        if abel != (0,0):
            abelian[early][abel]+=crossing_sign
            abelian[early][(0,0)]-=crossing_sign
        raw_by_cross.append({'crossing':c,'early':early,'sign':crossing_sign,'prefix':fmt(prefix),'closed_lobe':fmt(lobe),'based_loop':fmt(based),'normalized_loop':fmt(normalized),'abelian_exponents':list(abel)})
    ho={w:c for w,c in ho.items() if c}; hu={w:c for w,c in hu.items() if c}
    # Ordinary H lives in F2/Ad(x); canonicalize each term and its reflection image.
    ordinary={k:defaultdict(int) for k in ('o','u')}
    for key,poly in [('o',ho),('u',hu)]:
        for w,c in poly.items(): ordinary[key][canonical_adx(w)]+=c
    ordinary={k:{w:c for w,c in poly.items() if c} for k,poly in ordinary.items()}
    def reflect_ordinary(poly):
        out=defaultdict(int)
        for w,c in poly.items(): out[canonical_adx(psi(w))]+=c
        return {w:c for w,c in out.items() if c}
    rotate_ok=(ordinary['o']==reflect_ordinary(ordinary['u']) and ordinary['u']==reflect_ordinary(ordinary['o']))
    extended_ok=(ho=={psi(w):c for w,c in hu.items()} and hu=={psi(w):c for w,c in ho.items()})
    return {
      'ray_direction':[str(ray[0]),str(ray[1])],
      'tail':list(map(str,tail)),'head':list(map(str,head)),
      'cut_paths_disjoint':True,'cuts_avoid_delta_except_endpoint':True,
      'ray_events':[{'arc':arc,'segment':j,'segment_t':str(t),'cut':letter[0],'exponent':letter[1],'ray_t':str(rt)} for arc,j,t,letter,rt in events],
      'relative_h_word':fmt(raw_h),'relative_h_word_letters':list(raw_h),'tail_twist_exponent':a,'head_twist_exponent':b,
      'homotopy_type_trivial':True,
      'crossings':raw_by_cross,
      'ordinary_Ho':polynomial_text(ordinary['o']),'ordinary_Hu':polynomial_text(ordinary['u']),'ordinary_H_rotation_equal':rotate_ok,
      'extended_Ho_normalized':polynomial_text(ho),'extended_Hu_normalized':polynomial_text(hu),'extended_H_rotation_equal':extended_ok,
      'abelianized_Ho':{str(k):v for k,v in sorted(abelian['o'].items()) if v},'abelianized_Hu':{str(k):v for k,v in sorted(abelian['u'].items()) if v},
      'layout_metadata':layout.metadata,
    }

def main():
    records={r['id']:r for r in json.loads(CATALOGUE.read_text())['records']}
    result={'schema':'nikonov-planar-extended-H-six-rays-v2','paper':'Igor Nikonov, Homotopy index polynomials for knotoids, arXiv:2607.04737v1, §§2.4–2.7 and 3, especially Def.7, Prop.7, Example 5.','source_hashes':{'catalogue':digest(CATALOGUE),'plot_model':digest(PLOT/'model.py'),'plot_layout':digest(PLOT/'layout.py'),'homotopy_index':digest(ROOT/'remaining_analysis'/'homotopy_index'/'homotopy_index.py'),'checker':digest(Path(__file__))},'method':'For each diagram use the existing optimal orthogonal layout. For each rational direction in all four quadrants, draw parallel rays from tail/head; reject any ray through a bend/crossing vertex or collinear with endpoint delta. Exact Fraction segment intersections are signed by det(ray,strand); concatenate in traversal order. Crossing index is P·lobe·P^-1. Normalize the extended triple by tail twist x^-a and head twist y^-b when h=x^a y^b; loops are conjugated together by x^-a. Compare rotation via Prop.7 ψ(x)=x^-1, ψ(y)=y^-1, order preserved. Check abelianized lobe polynomials against independent face-potential implementation.', 'ray_directions':[[str(x),str(y)] for x,y in RAYS], 'diagrams':{}}
    for name in IDS:
        r=records[name];g=r['gauss'];diagram=Diagram(tuple(g['visits']),tuple(1 if x=='+' else -1 for x in g['signs']),tuple(g['exterior']))
        layout=layout_diagram(diagram,time_limit=60)
        computed=[]
        for ray in RAYS:
            v=calculate(name,diagram,layout,ray)
            if v is not None: computed.append(v)
        if len(computed)<3: raise RuntimeError(f'{name}: fewer than 3 generic rays')
        # Check abelianization against existing independent planar face-potential implementation.
        expected=homotopy_index.planar_homotopy_polynomials((diagram.code,g['signs'],diagram.exterior))
        for case in computed:
            for i,key in enumerate(('o','u')):
                got={tuple(map(int,k.strip('()').split(','))):v for k,v in case[f'abelianized_H{key}'].items()}
                want=expected[i]
                if {k:v for k,v in got.items() if v}!={k:v for k,v in want.items() if v}:
                    raise RuntimeError(f'{name}: abelianized H mismatch {key}: {got} != {want}')
        normalized={json.dumps({'o':x['extended_Ho_normalized'],'u':x['extended_Hu_normalized'],'eq':x['extended_H_rotation_equal']},sort_keys=True) for x in computed}
        if len(normalized)!=1: raise RuntimeError(f'{name}: normalized extended H changes with ray direction: {normalized}')
        result['diagrams'][name]={'source_gauss':g,'number_of_valid_generic_rays':len(computed),'rays':computed}
    # Four independent knot-type controls from the same planar catalogue.
    controls=[]
    for r in [x for x in records.values() if x.get('knotType')][:4]:
        g=r['gauss']; diagram=Diagram(tuple(g['visits']),tuple(1 if c=='+' else -1 for c in g['signs']),tuple(g['exterior']))
        layout=layout_diagram(diagram,time_limit=60)
        checks=[]
        for ray in RAYS:
            value=calculate(r['id'],diagram,layout,ray)
            if value is not None: checks.append(value)
        if len(checks)<3: raise RuntimeError(f"{r['id']}: insufficient control rays")
        abelian_expected=homotopy_index.planar_homotopy_polynomials((diagram.code,g['signs'],diagram.exterior))
        for case in checks:
            for i,key in enumerate(('o','u')):
                got={tuple(map(int,k.strip('()').split(','))):v for k,v in case[f'abelianized_H{key}'].items()}
                if {k:v for k,v in got.items() if v}!={k:v for k,v in abelian_expected[i].items() if v}: raise RuntimeError(f"{r['id']}: control H mismatch")
        if any(case['extended_Ho_normalized'] or case['extended_Hu_normalized'] for case in checks): raise RuntimeError(f"{r['id']}: knot-type control has nonzero extended H")
        controls.append({'id':r['id'],'source_gauss':g,'valid_generic_rays':len(checks),'crossing_count':diagram.n,'Ho_Hu_both_zero':True,'ray_invariance':True,'layout_metadata':layout.metadata})
    result['normal_knot_type_controls']=controls
    # Check exact extended-H invariance on the five already strict-replayed local-move fixtures.
    fixture_dir=ROOT/'remaining_analysis'/'homotopy_index'/'nonzero_strict_move_fixtures'
    fixture_rows=[]
    lines=(fixture_dir/'jobs.tsv').read_text().splitlines()
    headers=lines[0].split('\t')
    summary=json.loads((fixture_dir/'summary.json').read_text())
    cert_by_job={x['job_id']:x for x in summary['fixtures']}
    def parse_code(text):
        visits,signs,ext=text.split('|')
        return tuple(map(int,visits.replace(',',' ').split())),signs,tuple(map(int,ext.replace(',',' ').split())) if ext.strip() else ()
    for line in lines[1:]:
        fields=dict(zip(headers,line.split('\t'))); pair=[]
        for field in ('source_gc','target_gc'):
            code=parse_code(fields[field]); d=Diagram(code[0],tuple(1 if x=='+' else -1 for x in code[1]),code[2]); layout=layout_diagram(d,time_limit=60)
            cases=[]
            for ray in RAYS:
                case=calculate(fields['job_id'],d,layout,ray)
                if case is not None: cases.append(case)
            if not cases: raise RuntimeError(f"fixture {fields['job_id']}: no valid generic ray")
            normalized={json.dumps({'o':x['extended_Ho_normalized'],'u':x['extended_Hu_normalized']},sort_keys=True) for x in cases}
            if len(normalized)!=1: raise RuntimeError(f"fixture {fields['job_id']}: normalized H changes with ray direction")
            expected=homotopy_index.planar_homotopy_polynomials((d.code,code[1],d.exterior))
            for case in cases:
                for i,key in enumerate(('o','u')):
                    got={tuple(map(int,k.strip('()').split(','))):v for k,v in case[f'abelianized_H{key}'].items()}
                    if {k:v for k,v in got.items() if v}!={k:v for k,v in expected[i].items() if v}: raise RuntimeError(f"fixture {fields['job_id']}: H mismatch")
            pair.append({'first':cases[0],'valid_rays':len(cases)})
        source,target=(x['first'] for x in pair)
        invariant=(source['extended_Ho_normalized']==target['extended_Ho_normalized'] and source['extended_Hu_normalized']==target['extended_Hu_normalized'])
        fixture=cert_by_job[fields['job_id']]
        fixture_rows.append({'job_id':fields['job_id'],'move':fixture['move'],'source_valid_rays':pair[0]['valid_rays'],'target_valid_rays':pair[1]['valid_rays'],'source_relative_h':source['relative_h_word'],'target_relative_h':target['relative_h_word'],'source_extended_Ho':source['extended_Ho_normalized'],'target_extended_Ho':target['extended_Ho_normalized'],'source_extended_Hu':source['extended_Hu_normalized'],'target_extended_Hu':target['extended_Hu_normalized'],'extended_triple_H_preserved':invariant,'strict_certificate_sha256':fixture['certificate_sha256']})
        if not invariant: raise RuntimeError(f"fixture {fields['job_id']}: extended H changed across strict move")
    result['strict_move_fixtures']={'manifest_sha256':digest(fixture_dir/'jobs.tsv'),'summary_sha256':digest(fixture_dir/'summary.json'),'count':len(fixture_rows),'all_extended_H_preserved':True,'fixtures':fixture_rows}
    result['geometry_validation']='layout_diagram(validate=True) used for every code; its independent validator checks all arc polylines, orthogonality, distinct vertices/bends, unit clearance for all nonincident segments, prescribed crossing port order, and face orientation. Ray cuts are exact rational half-lines; any hit at a segment endpoint/bend/crossing is rejected. Parallel cuts are disjoint and are noncollinear with the endpoint delta, so they meet the straight delta only at their respective endpoint.'
    out=ROOT/'remaining_analysis'/'nonabelian_rays'/'extended_homotopy_results.json'
    out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(out)
    for name,data in result['diagrams'].items():
        v=data['rays'][0]
        print(name,'rays',data['number_of_valid_generic_rays'],'h',v['relative_h_word'],'ordinary_rot',v['ordinary_H_rotation_equal'],'extended_rot',v['extended_H_rotation_equal'],'Ho',v['extended_Ho_normalized'],'Hu',v['extended_Hu_normalized'])
if __name__=='__main__': main()
