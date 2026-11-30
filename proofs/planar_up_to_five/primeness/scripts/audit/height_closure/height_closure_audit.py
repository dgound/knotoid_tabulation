#!/usr/bin/env python3
"""Bounded height/ordered-closure audit for the 41 endpoint-exterior rows."""
import csv
import hashlib
import json
import sys
from collections import Counter, deque
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / "scripts/audit"
sys.path.insert(0, str(PACKAGE / "vendor"))

sys.dont_write_bytecode = True
REPO=AUDIT
sys.path.insert(0,str(REPO))
from tools.unresolved_obstructions.signed_height import (
    analyze_signed_height, _theta_words, _constituent, normalized_bracket,
)
from tools.lower_crossing.polynomials import parse_polynomial

HERE=Path(__file__).resolve().parent
PROJECT=PACKAGE
VERIFIED=AUDIT/'verified_sphere_trivial.json'
CATALOG=REPO/'output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt'
FRONTIER=PACKAGE/'unused_frontier_not_part_of_reproduction.tsv'
SUMMARY=HERE/'height_closure_summary.json'
REDUCTIONS=HERE/'unknot_closure_reductions.jsonl'
PRIME_CLOSURES=HERE/'prime_alternating_closure_certificates.jsonl'
INDEPENDENT_UNKNOT_VERIFY=HERE/'verified_closures.json'

def norm_closed(word,signs):
    labels={}; out=[]; out_signs=[]
    for x in word:
        old=abs(x)
        if old not in labels:
            labels[old]=len(labels)+1
            out_signs.append(signs[old-1])
        out.append(labels[old] if x>0 else -labels[old])
    return tuple(out),tuple(out_signs)

def closed_faces(word,signs):
    """Spherical rotation-system faces of a closed knot Gauss diagram."""
    n=len(signs); L=2*n
    if len(word)!=L or Counter(word)!=Counter([*range(1,n+1),*range(-n,0)]):
        raise ValueError('invalid closed knot Gauss word')
    rotations={}
    for c,sgn in enumerate(signs,1):
        over=word.index(c); under=word.index(-c)
        # Arc a runs from position a-1 to position a, cyclically.
        oo=((over+1)%L,0); oi=(over,1)
        uo=((under+1)%L,0); ui=(under,1)
        rotations[c]=[oo,uo,oi,ui] if sgn==1 else [oo,ui,oi,uo]
    owner={dart:c for c,cycle in rotations.items() for dart in cycle}
    darts={(a,e) for a in range(L) for e in (0,1)}
    if set(owner)!=darts: raise ValueError('closed knot rotation has missing darts')
    unseen=set(darts); faces=[]
    while unseen:
        start=min(unseen); face=[]; cur=start
        while cur in unseen:
            unseen.remove(cur);face.append(cur)
            opposite=(cur[0],1-cur[1]); cyc=rotations[owner[opposite]]
            cur=cyc[(cyc.index(opposite)+1)%4]
        if cur!=start: raise ValueError('closed face walk failed to close')
        faces.append(tuple(face))
    if len(faces)!=n+2: raise ValueError(f'closed shadow Euler face count mismatch: {len(faces)} vs {n+2}')
    return faces

def closed_rewrites(word,signs):
    n=len(signs); L=len(word)
    if n==0:return []
    faces=closed_faces(word,signs); out=[]
    old_signs={c:signs[c-1] for c in range(1,n+1)}
    def endpoints(arc): return ((arc-1)%L,arc%L)
    for face in faces:
        arcs=tuple(sorted({a for a,_ in face}))
        # R1 monogon: one face dart and one internal arc.
        if len(face)==1 and len(arcs)==1:
            arc=arcs[0]; a,b=endpoints(arc)
            crossing=abs(word[a])
            if abs(word[b])==crossing:
                kept=[x for x in word if abs(x)!=crossing]
                target=norm_closed(kept,signs)
                out.append(('R1',{'face_arcs':list(arcs),'crossing':crossing},target))
        # R2 bigon: two distinct arcs connecting the same crossings; the
        # two branches are over-over and under-under, with opposite writhe.
        if len(face)==2 and len(arcs)==2:
            endpoint_pairs=[endpoints(a) for a in arcs]
            positions=[x for pair in endpoint_pairs for x in pair]
            if len(set(positions))!=4: continue
            pair_labels=[]; pair_types=[]
            for a,b in endpoint_pairs:
                labels=frozenset((abs(word[a]),abs(word[b])))
                pair_labels.append(labels)
                pair_types.append(tuple(sorted((1 if word[a]>0 else -1,1 if word[b]>0 else -1))))
            if len(pair_labels[0])!=2 or pair_labels[0]!=pair_labels[1]:continue
            if set(pair_types)!={(-1,-1),(1,1)}:continue
            c1,c2=sorted(pair_labels[0])
            if old_signs[c1]==old_signs[c2]:continue
            keep_labels=set(range(1,n+1))-{c1,c2}
            kept=[x for x in word if abs(x) in keep_labels]
            target=norm_closed(kept,signs)
            out.append(('R2',{'face_arcs':list(arcs),'crossings':[c1,c2]},target))
        # R3 triangular face: three distinct arcs between three crossings.
        if len(face)==3 and len(arcs)==3:
            endpoint_pairs=[endpoints(a) for a in arcs]
            positions=[x for pair in endpoint_pairs for x in pair]
            if len(set(positions))!=6:continue
            edges=[];pair_types=[]
            for a,b in endpoint_pairs:
                labels=frozenset((abs(word[a]),abs(word[b])))
                if len(labels)!=2:break
                edges.append(labels)
                pair_types.append(tuple(sorted((1 if word[a]>0 else -1,1 if word[b]>0 else -1))))
            if len(edges)!=3 or len(set(edges))!=3:continue
            vertices=set().union(*edges)
            if len(vertices)!=3 or any(sum(v in edge for edge in edges)!=2 for v in vertices):continue
            if set(pair_types)!={(-1,-1),(1,1),(-1,1)}:continue
            swapped=list(word)
            for arc in arcs:
                a,b=endpoints(arc);swapped[a],swapped[b]=swapped[b],swapped[a]
            target=norm_closed(swapped,[old_signs[c] for c in range(1,n+1)])
            if target!=(tuple(word),tuple(signs)):
                out.append(('R3',{'face_arcs':list(arcs),'triangle_crossings':sorted(vertices)},target))
    # Exact deduplication preserves deterministic ordering.
    seen=set(); dedup=[]
    for item in out:
        if item[2] not in seen:seen.add(item[2]);dedup.append(item)
    return dedup

def reduce_closed_unknot(word,signs,max_states=100000):
    start=norm_closed(word,signs)
    seen={start:None};queue=deque([start])
    while queue:
        state=queue.popleft()
        if not state[0]:
            path=[];cur=state
            while seen[cur] is not None:
                previous,move=seen[cur];path.append(move);cur=previous
            return {'status':'reduced_to_empty','start_word':list(start[0]),'start_signs':list(start[1]),
                    'moves':list(reversed(path)),'visited_closed_diagrams':len(seen)}
        for kind,args,target in closed_rewrites(*state):
            if target not in seen:
                seen[target]=(state,{'kind':kind,'arguments':args,'result_word':list(target[0]),'result_signs':list(target[1])})
                queue.append(target)
                if len(seen)>=max_states:
                    return {'status':'state_limit_inconclusive','start_word':list(start[0]),'start_signs':list(start[1]),'visited_closed_diagrams':len(seen)}
    return {'status':'no_monotone_R1_R2_R3_reduction_found','start_word':list(start[0]),'start_signs':list(start[1]),'visited_closed_diagrams':len(seen)}

def is_prime_alternating_closed(word,signs):
    n=len(signs);L=len(word)
    if n<3 or not all((word[i]>0)!=(word[(i+1)%L]>0) for i in range(L)):
        return False,{'alternating':False,'connected':False,'two_edge_cut':None}
    edges=[(abs(word[i]),abs(word[(i+1)%L])) for i in range(L)]
    def connected_without(removed):
        adj={v:[] for v in range(1,n+1)}
        for i,(a,b) in enumerate(edges):
            if i in removed:continue
            adj[a].append(b);adj[b].append(a)
        reached={1};todo=[1]
        while todo:
            v=todo.pop()
            for z in adj[v]:
                if z not in reached:reached.add(z);todo.append(z)
        return len(reached)==n
    connected=connected_without(set())
    two_cut=None
    if connected:
        for i in range(L):
            for j in range(i+1,L):
                if not connected_without({i,j}):two_cut=[i,j];break
            if two_cut is not None:break
    return connected and two_cut is None,{'alternating':True,'connected':connected,'two_edge_cut':two_cut,'crossing_graph_edges':edges}

def find_prime_alternating(word,signs,max_states=100000):
    start=norm_closed(word,signs)
    seen={start:None};queue=deque([start])
    while queue:
        state=queue.popleft()
        ok,graph_audit=is_prime_alternating_closed(*state)
        if ok:
            path=[];cur=state
            while seen[cur] is not None:
                prev,move=seen[cur];path.append(move);cur=prev
            return {'status':'prime_alternating_diagram_found','start_word':list(start[0]),'start_signs':list(start[1]),
                    'target_word':list(state[0]),'target_signs':list(state[1]),'moves':list(reversed(path)),
                    'crossing_count':len(state[1]),'prime_graph_audit':graph_audit,'visited_closed_diagrams':len(seen)}
        for kind,args,target in closed_rewrites(*state):
            if target not in seen:
                seen[target]=(state,{'kind':kind,'arguments':args,'result_word':list(target[0]),'result_signs':list(target[1])})
                queue.append(target)
                if len(seen)>=max_states:
                    return {'status':'state_limit_inconclusive','start_word':list(start[0]),'start_signs':list(start[1]),'visited_closed_diagrams':len(seen)}
    return {'status':'no_prime_alternating_reduction_found','start_word':list(start[0]),'start_signs':list(start[1]),'visited_closed_diagrams':len(seen)}

def laurent_divides(divisor,dividend):
    """Exact Z[A,A^-1] divisibility, modulo Laurent monomial units."""
    if not divisor:return False
    exponents=sorted(set(divisor)|set(dividend))
    if any(e%4 for e in exponents):raise ValueError('bracket exponent not a multiple of 4')
    d={e//4:c for e,c in divisor.items()};b={e//4:c for e,c in dividend.items()}
    shift_d=min(d);shift_b=min(b)
    d={k-shift_d:v for k,v in d.items()};b={k-shift_b:v for k,v in b.items()}
    maxd=max(d);rem=dict(b);lead=d[maxd]
    while rem and max(rem)>=maxd:
        maxr=max(rem)
        if rem[maxr]%lead:return False
        q=rem[maxr]//lead;delta=maxr-maxd
        for k,v in d.items():
            rem[k+delta]=rem.get(k+delta,0)-q*v
            if rem[k+delta]==0:del rem[k+delta]
    return not rem

def main():
    verified=json.loads(VERIFIED.read_text())
    covered={x['name'] for x in verified['catalog_matches']}
    catalog=list(csv.DictReader(CATALOG.open(newline=''),delimiter='\t'))
    selected=[]
    for row in catalog:
        if row['name'] in covered:continue
        word=list(map(int,row['gc1'].split()));signs=list(row['gc2']);n=len(signs)
        exterior=set(map(int,row['gc3'].split()))
        has_tail=0 in exterior;has_head=2*n in exterior
        if has_tail or has_head:
            selected.append({'name':row['name'],'n':n,'word':word,'signs':signs,'exterior_arcs':sorted(exterior),
                             'catalog_status':row['status'],'catalog_is_knot_type':row['is.knottype']=='TRUE',
                             'has_tail_arc_exterior':has_tail,'has_head_arc_exterior':has_head,
                             'endpoint_category':'both' if has_tail and has_head else 'tail_only' if has_tail else 'head_only'})
    if len(catalog)!=1137 or len(covered)!=278 or len(selected)!=41:raise RuntimeError(f'unexpected inputs {len(catalog)=} {len(covered)=} {len(selected)=}')
    by_code={(tuple(r['word']),tuple(1 if s=='+' else -1 for s in r['signs']),tuple(r['exterior_arcs'])):r for r in selected}
    wanted=set(by_code);found={};cutoff=None;next_cross=[];scanned=0
    with FRONTIER.open(newline='') as f:
        reader=csv.DictReader(f,delimiter='\t')
        if reader.fieldnames!=['gauss_code','crossing_signs','exterior_arcs','loop_arrow_polynomial','dbc_jones','error']:
            raise RuntimeError('unexpected raw frontier schema')
        for line_no,r in enumerate(reader,2):
            gc=r['gauss_code'];c=tuple(map(int,gc.split())) if gc.strip() else ()
            n=len(c)//2
            if n>5:
                cutoff=n;next_cross=[n]
                for _ in range(99):
                    z=next(reader,None)
                    if z is None:break
                    next_cross.append(len(z['gauss_code'].split())//2 if z['gauss_code'].strip() else 0)
                break
            s=tuple(1 if x=='+' else -1 for x in r['crossing_signs'])
            e=tuple(sorted(map(int,r['exterior_arcs'].split()))) if r['exterior_arcs'].strip() else ()
            k=(c,s,e)
            if k in wanted:
                if k in found:raise RuntimeError(f'duplicate polynomial row for {k}')
                found[k]={'loop_arrow_polynomial':r['loop_arrow_polynomial'],'dbc_polynomial':r['dbc_jones'],
                          'error':r['error'] or None,'frontier_line':line_no}
            scanned+=1
    if cutoff!=6 or min(next_cross)<6:raise RuntimeError('frontier not verified sorted at <=5 cutoff')
    if set(found)!=wanted:raise RuntimeError(f'missing {len(wanted-set(found))} exact polynomial rows')
    zero_l=parse_polynomial('+ 1');zero_d=parse_polynomial('+ v')
    reduction_records=[];prime_closure_records=[];rows=[];height_counts=Counter();closure_unknot=Counter();planar_nontrivial=Counter();height1_exact=Counter()
    for r in selected:
        word=r['word'];signs=r['signs']
        h=analyze_signed_height(word,signs)
        paths=h['paths'];shortest=[x['path_tail_to_head'] for x in paths]
        theta,theta_signs=_theta_words(word,signs,shortest[0])
        over_word,over_signs=_constituent(theta,theta_signs,'zero','plus')
        under_word,under_signs=_constituent(theta,theta_signs,'zero','minus')
        over=normalized_bracket(over_word,over_signs);under=normalized_bracket(under_word,under_signs)
        key=(tuple(word),tuple(1 if s=='+' else -1 for s in signs),tuple(r['exterior_arcs']))
        poly=found[key]
        L=parse_polynomial(poly['loop_arrow_polynomial']);D=parse_polynomial(poly['dbc_polynomial']) if poly['dbc_polynomial'].strip() else None
        planar_diffs=[]
        if L!=zero_l:planar_diffs.append('loop_arrow')
        if D is not None and D!=zero_d:planar_diffs.append('dbc_jones')
        planar_nontrivial_by_inv=bool(planar_diffs)
        n=r['n'];upper=len(shortest[0]);height_counts[f'{n}:{upper}']+=1
        data={**r,'shortest_shortcut_length_upper_bound':upper,'all_shortest_paths_tail_to_head':shortest,
              'all_shortest_shortcut_sign_sequences':[x['shortcut_sign_sequence'] for x in paths],
              'index_polynomial':{str(k):v for k,v in h['index_polynomial'].items()},
              'signed_height_lower_bounds_from_index_polynomial':[h['degree_positive'],h['degree_negative']],
              'signed_heights_certified_by_sharp_path':[h['certified_h_plus'],h['certified_h_minus']],
              'shortcut_crossing_indices':[x['crossing_indices'] for x in paths],
              'ordered_over_closure':{'word':list(over_word),'signs':list(over_signs),'normalized_bracket':{str(k):v for k,v in over.items()}},
              'ordered_under_closure':{'word':list(under_word),'signs':list(under_signs),'normalized_bracket':{str(k):v for k,v in under.items()}},
              'planar_invariants':poly,'planar_nontriviality_by_inequality':planar_diffs,
              'spherical_nontriviality_inference_from_planar_nontriviality':planar_nontrivial_by_inv}
        if not r['catalog_is_knot_type'] and upper<=1 and planar_nontrivial_by_inv:
            for closure_name,cw,cs,bp in [('over',over_word,over_signs,over),('under',under_word,under_signs,under)]:
                if bp!={0:1}:continue
                reduction=reduce_closed_unknot(cw,cs)
                data[closure_name+'_closure_reduction']=reduction
                reduction_records.append({'name':r['name'],'closure':closure_name,'shortcut':shortest[0],**reduction})
                if reduction['status']=='reduced_to_empty':
                    data[closure_name+'_closure_actual_unknot_certified']=True
                    closure_unknot[closure_name]+=1
                    data['height_one_exact_from_nontriviality_and_unknot_closure']=True
                    height1_exact[r['name']]+=1
                    break
        if not r['catalog_is_knot_type'] and upper==1 and r['name'] not in height1_exact:
            # The other eight height-one drawings have no bracket-unknot closure.
            # Exhibit one closure as a verified prime alternating knot diagram,
            # then test its exact Laurent polynomial against the other closure.
            prime=find_prime_alternating(under_word,under_signs)
            if prime['status']=='prime_alternating_diagram_found':
                prime_poly=normalized_bracket(prime['target_word'],prime['target_signs'])
                if prime_poly!=under:raise RuntimeError(f'R-move path changed bracket on {r["name"]}')
                divides=laurent_divides(prime_poly,over)
                prime_record={'name':r['name'],'prime_closure':'under','shortcut_path':shortest[0],
                              'original_under_word':list(norm_closed(under_word,under_signs)[0]),
                              'original_under_signs':list(norm_closed(under_word,under_signs)[1]),
                              'reduction_to_prime_alternating_diagram':prime,
                              'prime_closure_polynomial':{str(k):v for k,v in prime_poly.items()},
                              'other_closure':'over','other_closure_polynomial':{str(k):v for k,v in over.items()},
                              'prime_polynomial_divides_other_closure':divides,
                              'shared_nontrivial_knot_factor_screen':'not_divisible' if not divides else 'inconclusive_divisible'}
                data['prime_alternating_under_closure_factor_screen']=prime_record
                prime_closure_records.append(prime_record)
        rows.append(data)
    with REDUCTIONS.open('w') as f:
        for r in reduction_records:f.write(json.dumps(r,separators=(',',':'))+'\n')
    with PRIME_CLOSURES.open('w') as f:
        for r in prime_closure_records:f.write(json.dumps(r,separators=(',',':'))+'\n')
    independent_verify=json.loads(INDEPENDENT_UNKNOT_VERIFY.read_text()) if INDEPENDENT_UNKNOT_VERIFY.exists() else None
    if independent_verify is not None and sorted(independent_verify.get('names',[]))!=sorted(height1_exact):
        raise RuntimeError('independent closure replay names differ from locally certified set')
    summary={'schema':'bounded-height-closure-audit-v1','scope':'41 remaining authoritative planar catalogue entries with tail or head endpoint arc in exterior; computations only, no classification labels',
             'sources':{'authoritative_catalogue':str(CATALOG),'verified_sphere_trivial':str(VERIFIED),'raw_frontier_polynomials':str(FRONTIER)},
             'small_source_sha256':{'authoritative_catalogue':hashlib.sha256(CATALOG.read_bytes()).hexdigest(),
                                    'verified_sphere_trivial':hashlib.sha256(VERIFIED.read_bytes()).hexdigest(),
                                    'signed_height_calculator':hashlib.sha256((REPO/'tools/unresolved_obstructions/signed_height.py').read_bytes()).hexdigest(),
                                    'height_closure_audit_script':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
             'catalogue_entry_count':len(catalog),'sphere_trivial_covered_names':len(covered),'remaining_entries':len(catalog)-len(covered),
             'selected_endpoint_exterior_entries':len(rows),'endpoint_category_counts':dict(Counter(r['endpoint_category'] for r in rows)),
             'both_exterior_knot_type_rows':[{'name':r['name'],'word':r['word'],'signs':r['signs'],'exterior_arcs':r['exterior_arcs'],'is_knot_type':r['catalog_is_knot_type']} for r in rows if r['endpoint_category']=='both'],
             'height_upper_bound_counts_by_crossings_and_shortcut_length':dict(sorted(height_counts.items())),
             'height_one_exact_certified_names':sorted(height1_exact),'height_one_exact_certified_count':len(height1_exact),
             'actual_unknot_closures_certified_by_kind':dict(closure_unknot),
             'independent_unknot_closure_replay':independent_verify,
             'other_height_one_prime_alternating_closure_names':[r['name'] for r in prime_closure_records],
             'other_height_one_polynomial_nondivisibility_names':[r['name'] for r in prime_closure_records if not r['prime_polynomial_divides_other_closure']],
             'all_rows':rows,
             'closed_unknot_reduction_certificates_file':str(REDUCTIONS),
             'prime_alternating_closure_certificates_file':str(PRIME_CLOSURES),
             'frontier_cutoff':{'rows_scanned_through_crossing_5':scanned,'first_crossing_above_5':cutoff,'next_100_min_crossings':min(next_cross)},
             'limitations':'Shortest dual path is an upper-bound witness only. Signed-height lower bounds are the index-polynomial degrees; exact total height 1 is certified only where a nontriviality inequality and an actual Reidemeister reduction of an ordered closure to the unknot both hold. Equal closure brackets alone are never used as unknot proofs. Four knot-type rows are reported separately without reassigning labels.'}
    SUMMARY.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps({k:summary[k] for k in ['endpoint_category_counts','height_upper_bound_counts_by_crossings_and_shortcut_length','height_one_exact_certified_names','actual_unknot_closures_certified_by_kind','other_height_one_prime_alternating_closure_names','other_height_one_polynomial_nondivisibility_names','both_exterior_knot_type_rows','frontier_cutoff']},indent=2))

if __name__=='__main__':main()
