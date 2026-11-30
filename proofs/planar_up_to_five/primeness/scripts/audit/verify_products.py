"""Independent verification by deleting each opposite factor in the plane.

This does not use the product constructor's exterior-union formula. Deleting
edges joins their incident faces in the dual graph. The original unbounded
face determines the induced unbounded face on each remaining factor.
"""
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[2]
AUDIT = PACKAGE / 'scripts/audit'

import sys

REPO = AUDIT
sys.path.insert(0, str(PACKAGE / 'vendor'))
from tools.knotoid_plot.model import Diagram
from tools.lower_crossing.polynomials import parse_polynomial


def key(fields):
    return (tuple(map(int, fields['gauss_code'].split())),
            tuple(1 if x == '+' else -1 for x in fields['crossing_signs']),
            tuple(map(int, fields['exterior_arcs'].split())))


@lru_cache(maxsize=60000)
def faces(code, signs):
    d = Diagram(code, signs, (0,))
    d.check_planar()
    return d.faces


def restrict_to_factor(source, cut, left):
    code, signs, exterior = source
    sf = faces(code, signs)
    owner = {h: i for i, face in enumerate(sf) for h in face}
    exterior_faces = [i for i, face in enumerate(sf)
                      if set(exterior) == {a for a, _ in face}]
    assert len(exterior_faces) == 1
    assert owner[cut, 0] == owner[cut, 1], 'joining edge is not a bridge'
    parent = list(range(len(sf)))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    removed = range(cut + 1, len(code) + 1) if left else range(cut)
    for arc in removed:
        parent[root(owner[arc, 0])] = root(owner[arc, 1])
    unbounded = root(exterior_faces[0])
    block = code[:cut] if left else code[cut:]
    labels = {}
    new_code, new_signs = [], []
    for v in block:
        old = abs(v)
        if old not in labels:
            labels[old] = len(labels) + 1
            new_signs.append(signs[old - 1])
        new_code.append(labels[old] * (1 if v > 0 else -1))
    nc, ns = tuple(new_code), tuple(new_signs)
    tf = faces(nc, ns)
    towner = {h: i for i, face in enumerate(tf) for h in face}
    kept = range(cut + 1) if left else range(cut, len(code) + 1)
    offset = 0 if left else cut
    marked = {towner[arc - offset, end]
              for arc in kept for end in (0, 1)
              if root(owner[arc, end]) == unbounded}
    assert len(marked) == 1, ('ambiguous induced exterior', marked)
    ne = tuple(sorted({a for a, _ in tf[next(iter(marked))]}))
    return nc, ns, ne


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('products', type=Path)
    ap.add_argument('--factor-data', type=Path, default=Path(__file__).parent / 'inventory/factor_invariants.jsonl')
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    trivial_loop = parse_polynomial('1')
    trivial_dbc = parse_polynomial('v')
    certified = {}
    with args.factor_data.open() as f:
        for line in f:
            row = json.loads(line)
            k = key(row['exact_fields'])
            assert k not in certified
            # Evaluation errors never provide a certificate.
            nontrivial = (not row['error'] and
                (parse_polynomial(row['loop_arrow_polynomial']) != trivial_loop
                 or parse_polynomial(row['dbc_jones']) != trivial_dbc))
            certified[k] = nontrivial
    counts = Counter()
    seen = set()
    digest = hashlib.sha256()
    with args.products.open('rb') as f:
        for number, raw in enumerate(f, 1):
            digest.update(raw)
            row = json.loads(raw)
            a, b, p = (key(row[x]) for x in ('factor_a', 'factor_b', 'product'))
            assert certified[a] and certified[b], ('uncertified factor', number)
            assert p not in seen, ('duplicate product', number)
            seen.add(p)
            cut = len(a[0])
            assert 0 < cut < len(p[0])
            assert {abs(x) for x in p[0][:cut]}.isdisjoint({abs(x) for x in p[0][cut:]})
            assert restrict_to_factor(p, cut, True) == a, ('left factor mismatch', number)
            assert restrict_to_factor(p, cut, False) == b, ('right factor mismatch', number)
            counts[len(p[1])] += 1
    result = {'verified_products': sum(counts.values()),
              'by_crossing': dict(sorted(counts.items())),
              'certificate_sha256': digest.hexdigest(),
              'method': 'dual-face deletion induces both factor exteriors; independent polynomial nontriviality comparisons',
              'failures': 0,
              'scope': 'positive displayed planar product certificates only; no topological exhaustiveness assertion'}
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
