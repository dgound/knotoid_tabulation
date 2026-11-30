"""Replay closed-knot certificates using the separate planar move verifier.

For each move, cut the closed knot outside its supporting face. The old
planar-knotoid verifier can then check it without a new closed-move rule.
"""
import json
import sys
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'


ROOT = AUDIT
sys.path.insert(0, str(PACKAGE / 'vendor'))
from tools.knotoid_plot.model import Diagram
from tools.gauss_rules.verify import _r1_rewrites, _r2_rewrites, _r3_rewrites
from tools.unresolved_obstructions.signed_height import normalized_bracket

HERE = Path(__file__).parent

def normalize(w, s):
    labels, out, signs = {}, [], []
    for x in w:
        if abs(x) not in labels:
            labels[abs(x)] = len(labels) + 1
            signs.append(s[abs(x)-1])
        out.append(labels[abs(x)] * (1 if x > 0 else -1))
    return tuple(out), tuple(signs)

def cyclic(w, s):
    if not w:
        return (), ()
    return min(normalize(w[i:] + w[:i], s) for i in range(len(w)))

def check_move(w, s, move):
    arcs = set(move['arguments']['face_arcs'])
    cut = next(i for i in range(len(w)) if i not in arcs)
    rw, rs = normalize(w[cut:] + w[:cut], s)
    bare = Diagram(rw, rs, (0,))
    exterior = tuple(sorted({a for f in bare.faces if (0, 0) in f for a, _ in f}))
    diagram = Diagram(rw, rs, exterior)
    diagram.check_planar()
    internal = tuple(sorted((a-cut) % len(w) for a in arcs))
    target = cyclic(move['result_word'], move['result_signs'])
    rewrites = {'R1': _r1_rewrites, 'R2': _r2_rewrites, 'R3': _r3_rewrites}
    assert any(r.internal_arcs == internal and cyclic(r.result.code, r.result.signs) == target
               for r in rewrites[move['kind']](diagram)), (w, s, move)

def direct_closure(row, kind, path):
    # Shortcut travels tail->head, whereas the closing arc travels head->tail.
    w, s = row['word'], [1 if x == '+' else -1 for x in row['signs']]
    n = len(s)
    polarity = 1 if kind == 'under' else -1
    inserts = {a: polarity*(n+j+1) for j, (a, _) in enumerate(path)}
    out = []
    for a in range(len(w)+1):
        if a in inserts:
            out.append(inserts[a])
        if a < len(w):
            out.append(w[a])
    out += [-polarity*(n+j+1) for j in reversed(range(len(path)))]
    return normalize(out, s + [-polarity*sign for _, sign in path])

def main():
    data = json.loads((HERE/'height_closure_summary.json').read_text())
    rows = {r['name']: r for r in data['all_rows']}
    counts, names = Counter(), []
    for c in map(json.loads, (HERE/'unknot_closure_reductions.jsonl').open()):
        assert c['status'] == 'reduced_to_empty'
        w, s = direct_closure(rows[c['name']], c['closure'], c['shortcut'])
        assert (w, s) == (tuple(c['start_word']), tuple(c['start_signs']))
        for move in c['moves']:
            check_move(w, s, move)
            w, s = tuple(move['result_word']), tuple(move['result_signs'])
            counts[move['kind']] += 1
        assert not w and not s
        names.append(c['name'])
    result = {'verified_unknot_closures': len(names), 'names': names,
              'verified_moves': dict(counts), 'failures': 0,
              'method': 'direct shortcut closure reconstruction; cut each closed move outside its face and replay with existing planar move verifier'}
    (HERE/'verified_closures.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))
    prime_names, prime_moves = [], Counter()
    for c in map(json.loads, (HERE/'prime_alternating_closure_certificates.jsonl').open()):
        r = c['reduction_to_prime_alternating_diagram']
        w, s = direct_closure(rows[c['name']], c['prime_closure'], c['shortcut_path'])
        assert (w, s) == (tuple(r['start_word']), tuple(r['start_signs']))
        for move in r['moves']:
            check_move(w, s, move)
            w, s = tuple(move['result_word']), tuple(move['result_signs'])
            prime_moves[move['kind']] += 1
        assert (w, s) == (tuple(r['target_word']), tuple(r['target_signs']))
        assert all(a*b < 0 for a, b in zip(w, w[1:]+w[:1]))
        for size in range(1, len(s)):
            for subset in map(set, combinations(range(1,len(s)+1), size)):
                assert sum((abs(a) in subset) != (abs(b) in subset)
                           for a, b in zip(w, w[1:]+w[:1])) >= 4
        q = normalized_bracket(w, s)
        ow, os = direct_closure(rows[c['name']], c['other_closure'], c['shortcut_path'])
        p = normalized_bracket(ow, os)
        assert q == {int(k):v for k,v in c['prime_closure_polynomial'].items()}
        assert p == {int(k):v for k,v in c['other_closure_polynomial'].items()}
        assert p != q
        p = {a-min(p):Fraction(b) for a,b in p.items()}
        q = {a-min(q):Fraction(b) for a,b in q.items()}
        while p and max(p) >= max(q):
            shift, coefficient = max(p)-max(q), p[max(p)]/q[max(q)]
            for a,b in q.items():
                p[a+shift] = p.get(a+shift,0)-coefficient*b
            p = {a:b for a,b in p.items() if b}
        assert p
        prime_names.append(c['name'])
    result = {'verified_prime_closure_certificates':len(prime_names), 'names':prime_names,
              'verified_moves':dict(prime_moves), 'failures':0,
              'prime_diagrams':'alternating; all nonempty proper vertex cuts have at least four edges',
              'other_closure_polynomial_not_divisible_by_prime_closure':True}
    (HERE/'verified_prime_closures.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))

if __name__ == '__main__':
    main()
