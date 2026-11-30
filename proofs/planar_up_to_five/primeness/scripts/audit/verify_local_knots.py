"""Recover local-knot factors by planar dual-face deletion, independently."""
import bisect
from collections import Counter
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[2]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))

from verify_products import faces, key
from tools.lower_crossing.polynomials import parse_polynomial


def induced(source, kept_positions, deleted_arcs, join_faces=True):
    code, signs, ext = source
    sf = faces(code, signs)
    owner = {h: i for i, f in enumerate(sf) for h in f}
    outside = [i for i, f in enumerate(sf) if {a for a, _ in f} == set(ext)]
    assert len(outside) == 1
    parent = list(range(len(sf)))
    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    if join_faces:
        for arc in deleted_arcs:
            parent[root(owner[arc, 0])] = root(owner[arc, 1])
    unbounded = root(outside[0])
    labels, nc, ns = {}, [], []
    for pos in kept_positions:
        v = code[pos]
        if abs(v) not in labels:
            labels[abs(v)] = len(labels) + 1
            ns.append(signs[abs(v) - 1])
        nc.append(labels[abs(v)] * (1 if v > 0 else -1))
    nc, ns = tuple(nc), tuple(ns)
    tf = faces(nc, ns)
    target_owner = {h: i for i, f in enumerate(tf) for h in f}
    marked = set()
    for arc in range(len(code) + 1):
        if arc in deleted_arcs:
            continue
        newarc = bisect.bisect_left(kept_positions, arc)
        for end in (0, 1):
            if root(owner[arc, end]) == unbounded:
                marked.add(target_owner[newarc, end])
    assert len(marked) == 1, ('ambiguous inherited face', marked)
    ne = tuple(sorted({a for a, _ in tf[next(iter(marked))]}))
    return nc, ns, ne


def main():
    here = Path(__file__).parent
    certified = set()
    zero_l, zero_d = parse_polynomial('1'), parse_polynomial('v')
    for r in map(json.loads, (here / 'inventory/factor_invariants.jsonl').open()):
        if not r['error'] and (parse_polynomial(r['loop_arrow_polynomial']) != zero_l or
                              parse_polynomial(r['dbc_jones']) != zero_d):
            certified.add(key(r['exact_fields']))
    counts, seen = Counter(), set()
    for r in map(json.loads, (here / 'cuts/local_knot_insertions_through5.jsonl').open()):
        a, b, p = (key(r[k]) for k in ('host', 'inserted_long_knot', 'product'))
        assert a in certified and b in certified
        assert p not in seen
        seen.add(p)
        i, j, n = r['insert_arc'], r['insert_arc'] + len(b[0]), len(p[0])
        assert 0 in b[2] and len(b[0]) in b[2]
        internal_labels = {abs(x) for x in p[0][i:j]}
        assert internal_labels.isdisjoint({abs(x) for x in p[0][:i] + p[0][j:]})
        sf = faces(p[0], p[1])
        owner = {h: idx for idx, f in enumerate(sf) for h in f}
        assert owner[i, 0] == owner[j, 0] and owner[i, 1] == owner[j, 1]
        # The host keeps a replacement arc across the knot disk. Its two
        # sides must not be joined by deleting the entire interior path.
        # Retained host-side markers in the actual exterior determine its face.
        host = induced(p, list(range(i)) + list(range(j, n)), set(range(i + 1, j)), False)
        knot = induced(p, list(range(i, j)), set(range(i)) | set(range(j + 1, n + 1)))
        assert host == a, ('host mismatch', r, host)
        assert knot == b, ('knot mismatch', r, knot)
        counts[len(p[1])] += 1
    result = {'verified_additional_local_knot_diagrams': sum(counts.values()),
              'by_crossing': dict(counts), 'failures': 0,
              'method': 'separating arc sides and retained exterior markers recover the host; dual-face deletion recovers the knot exterior'}
    (here / 'verified_local_knots.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
