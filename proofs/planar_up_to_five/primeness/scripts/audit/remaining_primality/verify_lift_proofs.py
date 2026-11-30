"""Independent reconstruction of branched-cover diagrams and prime lifts."""
import json
import sys
from itertools import combinations
from pathlib import Path
from endpoint_refs import refs_for, verified_endpoint_map, verified_nondivisible_names
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))


HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
sys.path[:0] = [str(HERE), str(AUDIT/'height_closure')]
from check_paths import require_limits, key, Diagram
from verify_closures import check_move, normalize
from height_closure_audit import closed_faces


def load(p):
    return json.loads(Path(p).read_text())


def reconstruct(entry, source):
    """Use traversal directions, independently of the discovery parity code."""
    d = Diagram(*source)
    d.check_planar()
    owners = {dart: i for i, face in enumerate(d.faces) for dart in face}
    tail, head = owners[0, 0], owners[len(source[0]), 0]
    face = tail
    seen = {face}
    cuts = entry['branch_cut_dual_arc_labels']
    for arc in cuts:
        a, b = owners[arc, 0], owners[arc, 1]
        assert a != b and face in (a, b)
        face = b if face == a else a
        assert face not in seen
        seen.add(face)
    assert face == head
    half, sheet = [], 0
    for pos, v in enumerate(source[0]):
        if pos in cuts:
            sheet ^= 1
        half.append((v, sheet, 1))
    assert len(source[0]) not in cuts and 0 not in cuts
    traversal = half + [(v, 1-bit, -direction) for v, bit, direction in reversed(half)]
    labels, visits, dirs, signs = {}, [], {}, []
    for v, bit, direction in traversal:
        old = (abs(v), bit)
        if old not in labels:
            labels[old] = len(labels)+1
        label = labels[old]
        visits.append(label if v > 0 else -label)
        dirs.setdefault(old, []).append(direction)
    for old in labels:
        assert len(dirs[old]) == 2
        signs.append(source[1][old[0]-1] * dirs[old][0] * dirs[old][1])
    result = (tuple(visits), tuple(signs))
    assert len(signs) == 2*d.n
    assert result == (tuple(map(int, entry['lift_closed_gauss_word'].split())),
                      tuple(1 if s=='+' else -1 for s in entry['lift_crossing_signs']))
    assert len(closed_faces(*result)) == len(signs)+2
    return result


def alternating_prime(word, signs):
    n = len(signs)
    assert n >= 3 and len(closed_faces(word, signs)) == n+2
    assert all(a*b < 0 for a,b in zip(word, word[1:]+word[:1]))
    edges = [(abs(a), abs(b)) for a,b in zip(word, word[1:]+word[:1])]
    assert all(a != b for a,b in edges)
    for size in range(1,n):
        for subset in map(set, combinations(range(1,n+1), size)):
            assert sum((a in subset) != (b in subset) for a,b in edges) >= 4


def main():
    caps = require_limits()
    original = {r['name']:r for r in load(AUDIT/'invariant_products/independent_divisibility.json')['results']}
    entries = {r['name']:r for r in load(HERE/'lift_screen.json')['entries']}
    rebuilt = {}
    for name, entry in entries.items():
        source = key(original[name]['catalog_exact_code'])
        assert source == key(entry['source'])
        rebuilt[name] = reconstruct(entry, source)
    verified, moves = [], 0
    for row in load(HERE/'lift_prime_search.json')['results']:
        if not row['prime_alternating_candidate']:
            continue
        w,s = rebuilt[row['name']]
        record = row['search']
        assert (w,s) == (tuple(record['start_word']), tuple(record['start_signs']))
        for move in record['moves']:
            check_move(w,s,move)
            w,s = tuple(move['result_word']),tuple(move['result_signs'])
            moves += 1
        assert (w,s) == (tuple(record['target_word']),tuple(record['target_signs']))
        alternating_prime(w,s)
        verified.append(row['name'])
    assert set(verified) == {'4_3','5_6'}
    earlier = load(HERE/'verified_new_proofs.json')
    pending = set(earlier['remaining_names'])
    endpoint_refs = verified_endpoint_map()
    fresh_nondivisible = verified_nondivisible_names()
    additional = set(verified)
    endpoint_transfers = {}
    for name in pending-additional:
        r = original[name]
        refs = refs_for(name, r['endpoint_catalog_names_for_normal_component'], endpoint_refs)
        if refs & set(verified):
            assert name in fresh_nondivisible
            additional.add(name)
            endpoint_transfers[name] = sorted(refs & set(verified))
    assert additional <= pending
    result = {'verified':True, 'lift_diagrams_independently_reconstructed':len(rebuilt),
              'spherical_prime_references':verified, 'closed_moves_independently_replayed':moves,
              'additional_planar_prime_names':sorted(additional),
              'endpoint_reference_transfers':endpoint_transfers,
              'remaining_names':sorted(pending-additional),
              'counts':{'previously_covered':earlier['counts']['total_covered'],
                        'additional':len(additional),
                        'total_covered':earlier['counts']['total_covered']+len(additional),
                        'remaining':len(pending-additional)},
              'resource_limits':caps,
              'theorem':'Prime reduced alternating lift, then Calcut--Metcalf-Burton (2016) Main Theorem; normality or previously verified DBC obstruction transfers planar primeness.',
              'scope':'A double cover of the sphere branched at the endpoints supplies the actual closed lift diagram. No inference of knot type or primeness from polynomial equality.'}
    (HERE/'verified_lift_proofs.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['counts'],sort_keys=True))


if __name__=='__main__':
    main()
