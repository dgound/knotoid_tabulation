"""Independent finite path replay, with streamed bindings to the raw generator."""
import hashlib
import json
import sys
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))


HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
REPO = AUDIT
sys.path[:0] = [str(AUDIT / 'missing_connections'), str(REPO)]
from verify_connections import key, replay_fresh, require_limits
from tools.knotoid_plot.model import Diagram
from tools.gauss_rules.verify import _r1_rewrites, _r2_rewrites, _r3_rewrites, verify_trace, parse_state
from tools.lower_crossing.polynomials import GaussDiagram, involution_images


def check_paths(pathfile):
    require_limits()
    bundle = json.loads(Path(pathfile).read_text())
    paths = bundle['paths']
    assert all(p['status'] == 'connected' for p in paths)
    needed = {n for p in paths for n in p['path_node_row_ids']}
    assert len(needed) < 50000
    codes = {0: ((), (), (0,))} if 0 in needed else {}
    h = hashlib.sha256()
    with (REPO / 'output/lower_crossing_20261003/generator_5_plane.tsv').open('rb') as f:
        for row_id, raw in enumerate(f, 1):
            h.update(raw)
            if row_id in needed:
                g, s, e = raw.decode().rstrip('\n').split('\t')
                codes[row_id] = key(dict(gauss_code=g, crossing_signs=s, exterior_arcs=e))
    assert row_id == 823904
    assert h.hexdigest() == '5e1501f6f2a8df2f7b78dad62e7ccd97fd273a56dcc4a3efaa95764c4b22aa6c'
    assert set(codes) == needed
    for c in codes.values():
        d = Diagram(*c)
        d.check_planar()
        assert any(set(c[2]) == {a for a, _ in f} for f in d.faces)
    replayed = set()
    for p in paths:
        nodes = p['path_node_row_ids']
        assert nodes[0] == p['request']['normal_row_id']
        assert nodes[-1] == p['terminal']['source_row_id']
        assert len(nodes) == len(p['steps']) + 1
        for a, b, step in zip(nodes, nodes[1:], p['steps']):
            assert step['from_row_id'] == a and step['to_row_id'] == b
            kind = step['kind']
            signature = json.dumps(step, sort_keys=True)
            if signature in replayed:
                continue
            if kind == 'fresh_trace_bridge':
                bridge = step['fresh_bridge']
                replay_fresh(bridge)
                src, dst = key(bridge['source_state']), key(bridge['target_state'])
                if not step['traverse_forward']:
                    src, dst = dst, src
                assert codes[a][:2] == src[:2] and codes[b][:2] == dst[:2]
            elif kind == 'archive_trace_bridge':
                cert = step['archive_trace']
                trace = cert['full_trace']
                assert verify_trace(trace)['status'] == 'verified'
                states = [trace['input']] + [s['after'] for s in trace['steps']]
                src = parse_state(states[cert.get('source_state_index', 0)])
                dst = parse_state(states[cert.get('target_state_index', len(states)-1)])
                if not step['traverse_forward']:
                    src, dst = dst, src
                assert codes[a][:2] == (src.code, src.signs)
                assert codes[b][:2] == (dst.code, dst.signs)
            elif kind == 'exterior_change_spherical_only':
                assert codes[a][:2] == codes[b][:2]
            else:
                edge = step['forest_edge']
                u, v = edge['source_row_id'], edge['target_row_id']
                assert {u, v} == {a, b} and edge['kind'] == kind
                if kind == 'symmetry':
                    images = {im.label: (im.diagram.crossings, im.diagram.signs, tuple(sorted(im.diagram.exterior_arcs)))
                              for im in involution_images(GaussDiagram(*codes[u]))}
                    assert images[edge['arguments']['transform']] == codes[v]
                else:
                    fn = {'R1': _r1_rewrites, 'R2': _r2_rewrites, 'R3': _r3_rewrites}[kind]
                    assert any((r.result.code, r.result.signs, r.result.exterior) == codes[v]
                               and tuple(r.internal_arcs) == tuple(edge['arguments']['internal_arcs'])
                               for r in fn(Diagram(*codes[u])))
            replayed.add(signature)
    return paths, codes, {'paths': len(paths), 'nodes': len(codes), 'distinct_steps_replayed': len(replayed)}
