"""Portable H-graph ribbon-face and erased-exterior checks."""
import itertools
from collections import defaultdict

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


