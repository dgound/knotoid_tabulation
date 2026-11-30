"""Root verification of crossing-change and prime-factor obstruction certificates."""
import json
import hashlib
import sys
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))


HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
sys.path[:0] = [str(HERE), str(AUDIT / 'invariant_products')]
from check_paths import check_paths, key, require_limits, Diagram
from endpoint_refs import refs_for, verified_endpoint_map
from verify_divisibility import parse_exact, split_v, divides_a


def load(path):
    return json.loads(Path(path).read_text())


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024**2), b''):
            h.update(b)
    return h.hexdigest()


def main():
    caps = require_limits()
    original = {r['name']: r for r in load(AUDIT / 'invariant_products/independent_divisibility.json')['results']}
    verified_seeds = load(AUDIT / 'height_closure/verified_seeds.json')
    assert verified_seeds.get('verified') is True
    seeds = {s['name']: s for s in verified_seeds['seeds']}
    endpoint_refs = verified_endpoint_map()
    prior = load(AUDIT / 'invariant_products/verified_independent_divisibility.json')
    assert prior['verified'] and prior['input_sha256'] == digest(AUDIT / 'invariant_products/independent_divisibility.json')
    conn = load(AUDIT / 'missing_connections/verified_connections.json')
    assert conn['verified'] and conn['paths_sha256'] == digest(AUDIT / 'missing_connections/paths.json')
    paths, codes, switch_stats = check_paths(HERE / 'switch_paths.json')
    byname = {p['request']['name']: p for p in paths}
    newseeds = set()
    for binding in load(HERE / 'switch_path_bindings.json')['bindings']:
        name = binding['catalogue_name']
        source = key(original[name]['catalog_exact_code'])
        assert source == key(binding['source_catalogue_code'])
        assert 0 in source[2] or len(source[0]) in source[2]
        assert parse_exact(original[name]['original_dbc']) != parse_exact('v')
        label = binding['crossing_label']
        assert 1 <= label <= len(source[1])
        word = tuple(-v if abs(v) == label else v for v in source[0])
        signs = tuple(-s if i+1 == label else s for i, s in enumerate(source[1]))
        switched = (word, signs, source[2])
        assert switched == key(binding['crossing_switched_code'])
        def successor(rotation):
            return {h: order[(i+1) % len(order)] for order in rotation.values() for i, h in enumerate(order)}
        assert successor(Diagram(*source).rotation) == successor(Diagram(*switched).rotation)
        path = byname[binding['request_name']]
        assert path['path_node_row_ids'][0] == binding['matched_generator_row']
        assert codes[path['path_node_row_ids'][0]][:2] == switched[:2]
        assert path['path_node_row_ids'][-1] == 0 and codes[0] == ((), (), (0,))
        newseeds.add(name)
    assert len(newseeds) == len(paths) == 7

    fpaths, fcodes, factor_stats = check_paths(HERE / 'factor_paths.json')
    fbyname = {p['request']['name']: p for p in fpaths}
    factor_proofs = {}
    for b in load(HERE / 'factor_path_bindings.json')['bindings']:
        p = fbyname[b['request_name']]
        assert p['path_node_row_ids'][0] == b['matched_generator_row']
        factor = key(b['factor_code'])
        assert fcodes[p['path_node_row_ids'][0]][:2] == factor[:2]
        terminal = p['terminal']
        assert terminal['names'] and set(terminal['names']) <= set(seeds)
        seed = seeds[terminal['names'][0]]
        scode = (tuple(seed['catalog_code']['word']),
                 tuple(seed['catalog_code']['signs']))
        assert fcodes[p['path_node_row_ids'][-1]][:2] == scode[:2]
        factor_proofs[factor[:2]] = seed['name']
    composite_names = set(conn['names_by_outcome']['spherical_composite_reference'])
    product_refs = {r['name']: r for r in conn['recovered_product_factors_by_candidate']}
    need_factors = set()
    factors_by_name = {}
    for name in composite_names:
        assert name in product_refs
        ff = [key(r) for r in product_refs[name]['factors']]
        assert all(f[:2] in factor_proofs and (0 in f[2] or len(f[0]) in f[2]) for f in ff)
        factors_by_name[name] = ff
        need_factors.update(ff)
    factor_polys = {}
    with (AUDIT / 'inventory/factor_invariants.jsonl').open() as f:
        for raw in f:
            r = json.loads(raw)
            code = key(r['exact_fields'])
            if code in need_factors:
                assert not r['error']
                q = split_v(parse_exact(r['dbc_jones']))
                assert set(q) == {1}
                factor_polys[code] = q[1]
                seed = seeds[factor_proofs[code[:2]]]
                sq = split_v(parse_exact(original[seed['name']]['original_dbc']))
                assert set(sq) == {1}
                assert q[1] in (sq[1], {-a: c for a, c in sq[1].items()})
    assert set(factor_polys) == need_factors
    new_composite_image_proofs = set()
    factor_tests = []
    for name in sorted(composite_names):
        p = split_v(parse_exact(original[name]['original_dbc']))
        outcomes = []
        for factor in factors_by_name[name]:
            q = factor_polys[factor]
            outcomes.extend(all(divides_a(v, d) for v in p.values()) for d in (q, {-a: c for a, c in q.items()}))
        if not any(outcomes):
            new_composite_image_proofs.add(name)
        factor_tests.append({'name': name, 'four_divisibility_results': outcomes})

    baseline_record = load(AUDIT / 'verified_baseline.json')
    assert baseline_record.get('verified') is True
    sphere_rows = load(AUDIT / 'verified_sphere_trivial.json')['catalog_matches']
    assert {r['name'] for r in sphere_rows} == {
        r['name'] for r in baseline_record['sphere_trivial']['catalog_matches']
    }
    baseline = (set(prior['names_by_criterion']['conditional_nondivisible_nonseed_names']) | set(seeds)
                | {r['name'] for r in sphere_rows}
                | set(conn['names_by_outcome']['spherical_prime_reference']))
    assert len(baseline) == 875
    new_normal_image_proofs = set(newseeds)
    endpoint_transfers = {}
    for name, row in original.items():
        if name in baseline or name in new_normal_image_proofs:
            continue
        refs = refs_for(name, row['endpoint_catalog_names_for_normal_component'], endpoint_refs)
        if refs & newseeds:
            assert name in prior['names_by_criterion']['nondivisible']
            new_normal_image_proofs.add(name)
            endpoint_transfers[name] = sorted(refs & newseeds)
    assert baseline.isdisjoint(new_normal_image_proofs | new_composite_image_proofs)
    assert new_normal_image_proofs.isdisjoint(new_composite_image_proofs)
    additional = new_normal_image_proofs | new_composite_image_proofs
    remaining = set(original) - baseline - additional
    result = {'verified': True, 'new_spherical_prime_references': sorted(newseeds),
              'new_planar_primes_from_spherical_prime_references': sorted(new_normal_image_proofs),
              'new_planar_primes_with_composite_spherical_images': sorted(new_composite_image_proofs),
              'factor_divisibility_checks': factor_tests, 'switch_path_replay': switch_stats,
              'factor_path_replay': factor_stats, 'endpoint_reference_transfers': endpoint_transfers,
              'remaining_names': sorted(remaining),
              'counts': {'previously_covered': 875, 'additional': len(additional),
                         'total_covered': len(baseline | additional), 'remaining': len(remaining)},
              'resource_limits': caps,
              'source_hashes': {p.name: digest(p) for p in [HERE/'switch_paths.json', HERE/'factor_paths.json',
                                HERE/'switch_path_bindings.json', HERE/'factor_path_bindings.json',
                                AUDIT/'inventory/factor_invariants.jsonl']},
              'claim_boundary': 'Primeness under the admissible planar product. Spherical bridges are not planar equivalences. Uses Corollary 1.4 of arXiv:2201.08213 and the DBC product obstruction with Turaev Theorem 4.2.'}
    assert result['counts']['total_covered'] + len(remaining) == 1137
    (HERE / 'verified_new_proofs.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['counts'], sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
