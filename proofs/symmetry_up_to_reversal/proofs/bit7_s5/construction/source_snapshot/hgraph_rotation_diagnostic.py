#!/usr/bin/env python3
"""Bounded H-graph rotation/order diagnostic; no group enumeration."""
import itertools, json
from pathlib import Path
from collections import defaultdict
import hgraph_extraction_pilot as pilot

ROOT = Path(__file__).resolve().parent
BASE = json.loads((ROOT / "hgraph_extraction_pilot.json").read_text())
INF_BASE = ("plus_tail", "end", "plus_head", "start", "minus_head", "start", "minus_tail", "end")


def edges_for(src_visits, row, candidate, flips):
    events = row["events"]
    by_arc = defaultdict(list)
    for ev in events:
        j, arc, delta = ev["event"], ev["arc"], ev["delta"]
        upper, lower = len(row["source_code"].split("|")[1]) + 2*j + 1, len(row["source_code"].split("|")[1]) + 2*j + 2
        block = [-upper, lower] if delta == 1 else [lower, -upper]
        if flips >> j & 1:
            block = block[::-1]
        by_arc[arc].append((j, block))
    zero = []
    choices = candidate["order_choices"]
    for arc in range(len(src_visits)+1):
        order = choices.get(str(arc), [j for j, _ in by_arc[arc]])
        for j in order:
            zero.extend(next(block for jj, block in by_arc[arc] if jj == j))
        if arc < len(src_visits):
            zero.append(src_visits[arc])
    ew = dict(candidate["edge_words"])
    ew["zero"] = zero
    return ew


def variant_rotations(edge_words, signs, tail_rev, head_rev, inf_perm):
    occ = defaultdict(dict)
    for edge, word in edge_words.items():
        for pos, val in enumerate(word):
            occ[abs(val)]["over" if val > 0 else "under"] = (edge, pos)
    rotations = {}
    for c, sign in enumerate(signs, 1):
        oe, op = occ[c]["over"]; ue, up = occ[c]["under"]
        oi, oo = (oe, op, 1), (oe, op+1, 0)
        ui, uo = (ue, up, 1), (ue, up+1, 0)
        rotations[("crossing", c)] = [oo, uo, oi, ui] if sign == "+" else [oo, ui, oi, uo]
    tail = [("zero",0,0),("plus_tail",0,0),("minus_tail",0,0)]
    head = [("zero",len(edge_words["zero"]),1),
            ("minus_head",len(edge_words["minus_head"]),1),
            ("plus_head",len(edge_words["plus_head"]),1)]
    inf = [("plus_tail",len(edge_words["plus_tail"]),1),
           ("plus_head",0,0),("minus_head",0,0),
           ("minus_tail",len(edge_words["minus_tail"]),1)]
    if tail_rev: tail = [tail[0],tail[2],tail[1]]
    if head_rev: head = [head[0],head[2],head[1]]
    inf = [inf[0]] + [inf[i] for i in inf_perm]
    rotations.update({("vertex","tail"):tail,("vertex","head"):head,("vertex","infinity"):inf})
    return rotations


def faces_and_boundary(edge_words, signs, exterior, n_old, tail_rev, head_rev, inf_perm):
    rotations = variant_rotations(edge_words, signs, tail_rev, head_rev, inf_perm)
    owner = {}
    for v, ports in rotations.items():
        for p in ports:
            assert p not in owner
            owner[p] = v
    expected = {(e,i,s) for e,w in edge_words.items() for i in range(len(w)+1) for s in (0,1)}
    assert set(owner) == expected
    opp = {(e,i,s):(e,i,1-s) for e,w in edge_words.items() for i in range(len(w)+1) for s in (0,1)}
    psucc = {p: ports[(i+1)%len(ports)]
             for ports in rotations.values() for i,p in enumerate(ports)}
    nxt = {d:psucc[opp[d]] for d in expected}
    assert set(nxt.values()) == expected
    unseen=set(expected); faces=[]
    while unseen:
        start=next(iter(unseen)); d=start; f=[]
        while d in unseen:
            unseen.remove(d); f.append(d); d=nxt[d]
        assert d==start
        faces.append(f)
    # DSU over complementary faces after deleting all auxiliary edge segments.
    fid={d:i for i,f in enumerate(faces) for d in f}
    parent=list(range(len(faces)))
    def find(x):
        while parent[x]!=x:
            parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b: parent[b]=a
    for e,w in edge_words.items():
        if e=="zero": continue
        for i in range(len(w)+1): union(fid[(e,i,0)],fid[(e,i,1)])
    infports=rotations[("vertex","infinity")]
    sectors=[fid[opp[p]] for p in infports]
    for f in sectors[1:]: union(sectors[0],f)
    root_inf=find(sectors[0])
    arc_boundary=set(); old_seen=0; zw=edge_words["zero"]
    for i in range(len(zw)+1):
        if any(find(fid[("zero",i,s)])==root_inf for s in (0,1)):
            arc_boundary.add(old_seen)
        if i<len(zw) and abs(zw[i])<=n_old:
            old_seen+=1
    return len(faces), sorted(arc_boundary)


def run_variant(row, candidate, src_visits, signs, exterior, flips):
    signs_total=list(candidate["crossing_signs"])
    edge_words=edges_for(src_visits,row,candidate,flips)
    m=len(signs_total); required=m+4
    answers=[]
    max_faces=-1
    for tr,hr in itertools.product((False,True), repeat=2):
        for perm in itertools.permutations((1,2,3)):
            f,boundary=faces_and_boundary(edge_words,signs_total,exterior,len(signs),
                                          tr,hr,perm)
            max_faces=max(max_faces,f)
            if f==required and boundary==sorted(exterior):
                answers.append({"tail_reversed":tr,"head_reversed":hr,
                                "infinity_order_indices":[0,*perm],
                                "faces":f,"exterior_boundary":boundary,
                                "event_block_flip_mask":flips,
                                "lane_order":candidate["order_choices"],
                                "edge_words":edge_words})
    return max_faces, answers


def main():
    summary={"rotation_orders_per_candidate":24,"results":{}}
    for name,row in BASE["rows"].items():
        src,signs,ext=pilot.code_parts(row["source_code"])
        first=[]
        max_first=0
        for ci,candidate in enumerate(row["candidates"]):
            mx,valid=run_variant(row,candidate,src,signs,ext,0)
            max_first=max(max_first,mx)
            first.extend(dict(x,candidate_index=ci) for x in valid)
        entry={"current_four_candidates":4,"max_faces_current":max_first,
               "valid_genus0_and_exterior_current":first,
               "internal_pair_flip_test_ran":not bool(first)}
        if not first:
            max_flipped=0; valid_flipped=[]
            for ci,candidate in enumerate(row["candidates"]):
                for mask in range(16):
                    mx,valid=run_variant(row,candidate,src,signs,ext,mask)
                    max_flipped=max(max_flipped,mx)
                    valid_flipped.extend(dict(x,candidate_index=ci) for x in valid)
            entry["max_faces_with_internal_pair_flips"]=max_flipped
            entry["valid_genus0_and_exterior_with_internal_pair_flips"]=valid_flipped
            entry["internal_pair_flip_assignments_tested"]=16
        summary["results"][name]=entry
    (ROOT/"hgraph_rotation_diagnostic.json").write_text(json.dumps(summary,indent=2)+"\n")
    for name,r in summary["results"].items():
        print(name,"max F current",r["max_faces_current"],
              "genus0+exterior combos",len(r["valid_genus0_and_exterior_current"]),
              "max F pair-flips",r.get("max_faces_with_internal_pair_flips"),
              "valid pair-flips",len(r.get("valid_genus0_and_exterior_with_internal_pair_flips",[])))


if __name__=="__main__": main()

