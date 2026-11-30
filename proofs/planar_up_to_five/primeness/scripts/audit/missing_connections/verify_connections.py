#!/usr/bin/env python3
"""Independent root review: bind every path to raw codes and replay every edge.

This verifier does not use the discovery DSU or its terminal classification.
Only requested codes are retained while the generator and factor data stream.
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))

import resource
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
REPO = AUDIT
sys.path[:0] = [str(REPO), str(AUDIT)]
from tools.knotoid_plot.model import Diagram
from tools.gauss_rules.verify import _r1_rewrites, _r2_rewrites, _r3_rewrites, verify_trace, parse_state
from tools.lower_crossing.polynomials import GaussDiagram, involution_images, parse_polynomial
from verify_products import restrict_to_factor, faces
from verify_local_knots import induced


def require_limits():
    assert sys.platform.startswith('linux')
    out = {}
    for name, cap in [('RLIMIT_AS', 256 * 1024**2), ('RLIMIT_CPU', 120)]:
        values = resource.getrlimit(getattr(resource, name))
        assert all(0 < x <= cap for x in values), (name, values)
        out[name] = values
    return out


def key(c):
    e = c['exterior_arcs']
    if isinstance(e, str):
        e = e.split()
    return (tuple(map(int, c['gauss_code'].split())),
            tuple(1 if x == '+' else -1 for x in c['crossing_signs']),
            tuple(sorted(map(int, e))))


def code_record(code):
    return {'gauss_code': ' '.join(map(str, code[0])),
            'crossing_signs': ''.join('+' if s > 0 else '-' for s in code[1]),
            'exterior_arcs': list(code[2])}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024**2), b''):
            h.update(b)
    return h.hexdigest()


def replay_fresh(bridge):
    """Reconstruct local moves in a fresh certificate, including additions."""
    current = key(bridge['source_state'])
    counts = Counter()
    maximum = len(current[1])
    for step in bridge['search_trace']['steps']:
        before, after = key(step['before']), key(step['after'])
        assert current == before, 'discontinuous fresh certificate'
        for c in (before, after):
            diagram = Diagram(*c)
            diagram.check_planar()
            assert any(set(c[2]) == {arc for arc, _ in f} for f in diagram.faces)
        kind = step['kind']
        if kind == 'exterior':
            assert before[:2] == after[:2]
        else:
            source, target = (after, before) if kind.startswith('add_') else (before, after)
            move = kind.removeprefix('add_')
            fn = {'R1': _r1_rewrites, 'R2': _r2_rewrites, 'R3': _r3_rewrites}[move]
            assert any((r.result.code, r.result.signs, r.result.exterior) == target
                       for r in fn(Diagram(*source))), ('invalid fresh move', step)
        current = after
        counts[kind] += 1
        maximum = max(maximum, len(current[1]))
    assert current == key(bridge['target_state'])
    return counts, maximum


def main():
    caps = require_limits()
    report = json.loads((HERE / 'paths.json').read_text())
    original = json.loads((AUDIT / 'invariant_products/independent_divisibility.json').read_text())
    catalog_rows_by_name = {r['name']: r for r in original['results']}
    wanted = {r['name']: r for r in original['results']
              if not r['dbc_divisible_by_Q'] and
              not r['normal_component_matches_one_of_41_endpoint_catalog_entries']}
    assert len(wanted) == 143
    paths = report['paths']
    assert len(paths) == 143
    assert {p['request']['name'] for p in paths} == set(wanted)
    needed = {n for p in paths if p['status'] == 'connected' for n in p['path_node_row_ids']}
    assert len(needed) <= 50000
    codes = {0: ((), (), (0,))} if 0 in needed else {}
    generator = REPO / 'output/lower_crossing_20261003/generator_5_plane.tsv'
    h = hashlib.sha256()
    with generator.open('rb') as f:
        for n, raw in enumerate(f, 1):
            h.update(raw)
            if n in needed:
                g, s, e = raw.decode().rstrip('\n').split('\t')
                codes[n] = key(dict(gauss_code=g, crossing_signs=s, exterior_arcs=e))
    assert n == 823904
    assert h.hexdigest() == '5e1501f6f2a8df2f7b78dad62e7ccd97fd273a56dcc4a3efaa95764c4b22aa6c'
    assert codes.keys() == needed
    for c in codes.values():
        d = Diagram(*c)
        d.check_planar()
        assert any(set(c[2]) == {a for a, _ in face} for face in d.faces)

    # Endpoint references are tied to the source catalogue data, not discovered
    # target-component representatives. Their proof statuses remain separate.
    endpoints = {int(r['catalog_row_id']): r for r in original['results']
                 if 0 in key(r['catalog_exact_code'])[2] or
                 len(key(r['catalog_exact_code'])[0]) in key(r['catalog_exact_code'])[2]}
    assert len(endpoints) == 41
    verified_seed_doc = json.loads((AUDIT / 'height_closure/verified_seeds.json').read_text())
    assert verified_seed_doc.get('verified') is True
    seed_names = {s['name'] for s in verified_seed_doc['seeds']}
    assert len(seed_names) == 20

    # Product terminal bindings are independently recovered from exact product
    # codes in the original certificate files, ignoring discovery role claims.
    terminals = {p['path_node_row_ids'][-1] for p in paths if p['status'] == 'connected'}
    need_products = {codes[n] for n in terminals if n not in endpoints}
    products = {}
    for filename in ['products_through5.jsonl', 'local_knot_insertions_through5.jsonl']:
        with (AUDIT / 'cuts' / filename).open() as f:
            for line, raw in enumerate(f, 1):
                r = json.loads(raw)
                p = key(r['product'])
                if p not in need_products or p in products:
                    continue
                names = ('factor_a', 'factor_b') if 'factor_a' in r else ('host', 'inserted_long_knot')
                a, b = (key(r[x]) for x in names)
                if not all(0 in c[2] or len(c[0]) in c[2] for c in (a, b)):
                    continue
                if 'factor_a' in r:
                    cut = len(a[0])
                    assert 0 < cut < len(p[0])
                    assert {abs(x) for x in p[0][:cut]}.isdisjoint({abs(x) for x in p[0][cut:]})
                    assert restrict_to_factor(p, cut, True) == a
                    assert restrict_to_factor(p, cut, False) == b
                else:
                    i, j, length = r['insert_arc'], r['insert_arc'] + len(b[0]), len(p[0])
                    assert 0 in b[2] and len(b[0]) in b[2]
                    assert {abs(x) for x in p[0][i:j]}.isdisjoint({abs(x) for x in p[0][:i] + p[0][j:]})
                    owner = {dart: k for k, face in enumerate(faces(p[0], p[1])) for dart in face}
                    assert owner[i, 0] == owner[j, 0] and owner[i, 1] == owner[j, 1]
                    assert induced(p, list(range(i)) + list(range(j, length)), set(range(i + 1, j)), False) == a
                    assert induced(p, list(range(i, j)), set(range(i)) | set(range(j + 1, length + 1))) == b
                products[p] = {'file': filename, 'line': line, 'factors': (a, b)}
    assert products.keys() == need_products, 'some terminal has no independently verified product factorization'
    factor_keys = {c for p in products.values() for c in p['factors']}
    factors = {}
    zero_l, zero_d = parse_polynomial('1'), parse_polynomial('v')
    with (AUDIT / 'inventory/factor_invariants.jsonl').open() as f:
        for raw in f:
            r = json.loads(raw)
            c = key(r['exact_fields'])
            if c in factor_keys:
                assert not r['error']
                assert parse_polynomial(r['loop_arrow_polynomial']) != zero_l or parse_polynomial(r['dbc_jones']) != zero_d
                factors[c] = {'loop_arrow': r['loop_arrow_polynomial'], 'dbc': r['dbc_jones']}
    assert factors.keys() == factor_keys

    replayed = set()
    counts, kinds = Counter(), Counter()
    names_by_result = defaultdict(list)
    max_steps = 0
    endpoint_names = Counter()
    archive_moves = Counter()
    fresh_moves = Counter()
    max_crossings_seen = max((len(c[1]) for c in codes.values()), default=0)
    recovered_endpoint_refs = []
    recovered_product_factors = []
    for p in paths:
        name = p['request']['name']
        if p['status'] != 'connected':
            counts['unconnected'] += 1
            names_by_result['unconnected'].append(name)
            continue
        nodes = p['path_node_row_ids']
        assert nodes[0] == wanted[name]['normal_row_id']
        assert codes[nodes[0]] == key(wanted[name]['normal_exact_code'])
        assert nodes[-1] == p['terminal']['source_row_id']
        assert len(nodes) == len(p['steps']) + 1
        max_steps = max(max_steps, len(p['steps']))
        for a, b, step in zip(nodes, nodes[1:], p['steps']):
            assert step['from_row_id'] == a and step['to_row_id'] == b
            if step['kind'] == 'fresh_trace_bridge':
                bridge = step['fresh_bridge']
                signature = ('fresh', hashlib.sha256(json.dumps(bridge, sort_keys=True).encode()).hexdigest())
                if signature not in replayed:
                    move_counts, maximum = replay_fresh(bridge)
                    fresh_moves.update(move_counts)
                    max_crossings_seen = max(max_crossings_seen, maximum)
                source, target = key(bridge['source_state']), key(bridge['target_state'])
                if not step['traverse_forward']:
                    source, target = target, source
                assert codes[a][:2] == source[:2] and codes[b][:2] == target[:2]
            elif step['kind'] == 'archive_trace_bridge':
                trace = step['archive_trace']['full_trace']
                signature = ('archive', hashlib.sha256(json.dumps(trace, sort_keys=True).encode()).hexdigest())
                if signature not in replayed:
                    verify_trace(trace)
                    archive_moves.update(s['kind'] for s in trace['steps'])
                    max_crossings_seen = max(max_crossings_seen, len(trace['input'][1]),
                                             *(len(s['after'][1]) for s in trace['steps']))
                cert = step['archive_trace']
                states = [trace['input']] + [s['after'] for s in trace['steps']]
                source_index = cert.get('source_state_index', 0)
                target_index = cert.get('target_state_index', len(states) - 1)
                assert type(source_index) is int and type(target_index) is int
                assert 0 <= source_index < len(states) and 0 <= target_index < len(states)
                source, target = parse_state(states[source_index]), parse_state(states[target_index])
                if not step['traverse_forward']:
                    source, target = target, source
                assert codes[a][:2] == (source.code, source.signs)
                assert codes[b][:2] == (target.code, target.signs)
            elif step['kind'] == 'exterior_change_spherical_only':
                assert codes[a][:2] == codes[b][:2]
                signature = ('exterior', min(a, b), max(a, b))
            else:
                edge = step['forest_edge']
                u, v, kind = edge['source_row_id'], edge['target_row_id'], edge['kind']
                assert {u, v} == {a, b} and kind == step['kind']
                signature = (kind, u, v, json.dumps(edge['arguments'], sort_keys=True))
                if signature not in replayed:
                    if kind == 'symmetry':
                        images = {im.label: (im.diagram.crossings, im.diagram.signs, tuple(sorted(im.diagram.exterior_arcs)))
                                  for im in involution_images(GaussDiagram(*codes[u]))}
                        assert images[edge['arguments']['transform']] == codes[v]
                    else:
                        fn = {'R1': _r1_rewrites, 'R2': _r2_rewrites, 'R3': _r3_rewrites}[kind]
                        assert any((rw.result.code, rw.result.signs, rw.result.exterior) == codes[v]
                                   and tuple(rw.internal_arcs) == tuple(edge['arguments']['internal_arcs'])
                                   for rw in fn(Diagram(*codes[u])))
            if signature not in replayed:
                replayed.add(signature)
                kinds[step['kind']] += 1
        end = nodes[-1]
        if end in endpoints:
            ref = endpoints[end]
            assert codes[end] == key(ref['catalog_exact_code'])
            metadata_names = set(p['terminal'].get('names', []))
            assert ref['name'] in metadata_names
            assert key(p['terminal']['code']) == codes[end]
            for endpoint_name in metadata_names:
                assert endpoint_name in catalog_rows_by_name
                assert key(catalog_rows_by_name[endpoint_name]['catalog_exact_code']) == codes[end]
            recovered_endpoint_refs.append({
                'name': name,
                'terminal_row_id': end,
                'endpoint_reference_name': ref['name'],
                'endpoint_reference_names': sorted(metadata_names),
                'endpoint_code': code_record(codes[end]),
            })
            outcome = 'spherical_prime_reference' if ref['name'] in seed_names else 'spherical_endpoint_reference_pending_prime_proof'
            endpoint_names[ref['name']] += 1
        else:
            assert codes[end] in products
            terminal = p['terminal']
            assert key(terminal['product_exact_code']) == codes[end]
            cached = terminal['product_reference']
            fields = ('factor_a_exact_code', 'factor_b_exact_code') if 'factor_a_exact_code' in cached else (
                'host_exact_code', 'inserted_long_knot_exact_code')
            cached_factors = {key(cached[field]) for field in fields}
            actual_product = products[codes[end]]
            actual_factors = set(actual_product['factors'])
            assert cached_factors == actual_factors, (
                name, cached_factors, actual_factors)
            recovered_product_factors.append({
                'name': name,
                'terminal_row_id': end,
                'product_code': code_record(codes[end]),
                'factors': [code_record(f) for f in actual_product['factors']],
            })
            outcome = 'spherical_composite_reference'
        counts[outcome] += 1
        names_by_result[outcome].append(name)

    prior = json.loads((AUDIT / 'invariant_products/verified_independent_divisibility.json').read_text())
    assert prior['verified'] and prior['input_sha256'] == digest(AUDIT / 'invariant_products/independent_divisibility.json')
    trivial_image = json.loads((AUDIT / 'verified_sphere_trivial.json').read_text())
    baseline = json.loads((AUDIT / 'verified_baseline.json').read_text())
    assert baseline.get('verified') is True
    assert {r['name'] for r in trivial_image['catalog_matches']} == {
        r['name'] for r in baseline['sphere_trivial']['catalog_matches']
    }
    baseline = set(json.loads((AUDIT / 'verified_baseline.json').read_text())['covered_names'])
    additional = set(names_by_result['spherical_prime_reference'])
    assert len(baseline) == 804 and baseline.isdisjoint(additional)
    assert additional <= set(prior['names_by_criterion']['nondivisible'])
    coverage = {'previous_covered_entries': len(baseline), 'additional_covered_entries': len(additional),
                'total_covered_entries': len(baseline | additional),
                'remaining_entries': 1137 - len(baseline | additional),
                'basis': 'New spherical-prime connections combined with previously independently verified DBC nondivisibility and the admissible-product criterion.'}
    result = {'verified': True, 'catalogue_entries': 143, 'outcomes': dict(counts),
              'names_by_outcome': dict(names_by_result), 'endpoint_names': dict(endpoint_names),
              'recovered_endpoint_references_by_candidate': recovered_endpoint_refs,
              'recovered_product_factors_by_candidate': recovered_product_factors,
              'distinct_edges_replayed': len(replayed), 'edges_by_kind': dict(kinds),
              'maximum_path_steps': max_steps, 'path_nodes_checked': len(codes),
              'archive_move_counts': dict(archive_moves), 'maximum_crossings_in_certificates': max_crossings_seen,
              'fresh_move_counts': dict(fresh_moves),
              'primeness_coverage': coverage,
              'product_terminals_independently_refactored': len(products),
              'nontrivial_endpoint_exterior_factors_checked': len(factors),
              'resource_limits': caps, 'peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
              'paths_sha256': digest(HERE / 'paths.json'),
              'scope': 'Connections of spherical images, up to permitted involutions. No planar catalogue entries are identified or relabelled. Composite spherical images do not imply composite planar knotoids.'}
    (HERE / 'verified_connections.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'names_by_outcome'}, indent=2), flush=True)


if __name__ == '__main__':
    main()
