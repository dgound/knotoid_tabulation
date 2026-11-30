#!/usr/bin/env python3
"""Check four endpoint-closed diagrams combinatorially, ignoring table status."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
CATALOG = AUDIT / 'output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt'
WANTED = {'3_1', '4_1', '5_1', '5_2'}


def connected_components(n, edges):
    adj = {v: set() for v in range(1, n + 1)}
    for x, y in edges:
        if x != y:
            adj[x].add(y)
            adj[y].add(x)
    components = []
    unseen = set(adj)
    while unseen:
        start = min(unseen)
        stack = [start]
        unseen.remove(start)
        comp = []
        while stack:
            v = stack.pop()
            comp.append(v)
            for w in adj[v] & unseen:
                unseen.remove(w)
                stack.append(w)
        components.append(sorted(comp))
    return components


def analyze(name, gauss_text, sign_text, exterior_text):
    word = tuple(map(int, gauss_text.split()))
    signs = tuple(1 if x == '+' else -1 for x in sign_text)
    exterior = tuple(sorted(map(int, exterior_text.split())))
    n = len(signs)
    if len(word) != 2 * n or set(abs(x) for x in word) != set(range(1, n + 1)):
        raise ValueError(f'{name}: malformed Gauss word')
    if any(word.count(c) != 1 or word.count(-c) != 1 for c in range(1, n + 1)):
        raise ValueError(f'{name}: crossing visits not signed-paired')
    endpoints_external = 0 in exterior and 2 * n in exterior
    if not endpoints_external:
        raise ValueError(f'{name}: the two endpoint arcs are not both exterior')

    # The endpoint arcs are joined by a simple shortcut in this same face.
    # It adds no crossing visit, so the closed cyclic over/under sequence is
    # just the word with its last and first entries adjacent.
    alternating = all((word[i] > 0) != (word[(i + 1) % len(word)] > 0)
                      for i in range(len(word)))
    edges = [(abs(word[i]), abs(word[(i + 1) % len(word)])) for i in range(len(word))]
    components = connected_components(n, edges)

    min_cut = None
    cut_cert = None
    subsets_checked = 0
    vertices = set(range(1, n + 1))
    for mask in range(1, (1 << n) - 1):
        subset = {v for v in range(1, n + 1) if mask & (1 << (v - 1))}
        cut_edges = [i for i, (u, v) in enumerate(edges) if (u in subset) != (v in subset)]
        subsets_checked += 1
        if min_cut is None or len(cut_edges) < min_cut:
            min_cut = len(cut_edges)
            cut_cert = {'subset': sorted(subset), 'complement': sorted(vertices - subset),
                        'crossing_arc_edge_ids': cut_edges}
    return {
        'name': name,
        'crossings': n,
        'gauss_word': list(word),
        'crossing_signs': ''.join('+' if x > 0 else '-' for x in signs),
        'exterior_arcs': list(exterior),
        'endpoint_arcs_both_exterior': endpoints_external,
        'shortcut': 'join head to leg by a simple arc in the designated exterior face; no new crossing',
        'cyclic_over_under_alternating': alternating,
        'projection_vertices': n,
        'projection_edges_cyclic_visit_pairs': [list(e) for e in edges],
        'projection_connected_components': components,
        'projection_connected': len(components) == 1,
        'proper_nonempty_vertex_subsets_checked': subsets_checked,
        'minimum_edge_cut_over_all_proper_vertex_subsets': min_cut,
        'minimum_edge_cut_certificate': cut_cert,
        'no_two_edge_cut': min_cut is not None and min_cut > 2,
    }


def main():
    rows = {}
    with CATALOG.open(newline='') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            if row['name'] in WANTED:
                # The status column is intentionally neither read nor used.
                rows[row['name']] = analyze(row['name'], row['gc1'], row['gc2'], row['gc3'])
    missing = WANTED - set(rows)
    if missing:
        raise RuntimeError(f'missing selected diagram data: {sorted(missing)}')
    result = {
        'method': 'Gauss-word closure plus exact enumeration of every nonempty proper crossing-label subset',
        'selection': 'four diagram identifiers were used only to retrieve exact Gauss fields; catalog status was ignored',
        'diagrams': [rows[name] for name in sorted(rows)],
        'all_pass': all(r['endpoint_arcs_both_exterior'] and r['cyclic_over_under_alternating']
                        and r['projection_connected'] and r['no_two_edge_cut'] for r in rows.values()),
        'prime_diagram_inference': 'A two-point separating circle with crossings on both sides would induce a two-edge cut of the crossing projection. The complete subset check rules this out; with connected alternating closures, apply Purcell, Hyperbolic Knot Theory, Corollary 11.19 to infer the closed classical knots are prime.',
        'knotoid_inference': 'Turaev, Knotoids, Theorem 4.1 transfers prime-knot status to the associated spherical knotoid. Normality and the admissible planar-product convention can then be used for the planar conclusion; see AUDIT.md criterion proof.',
        'catalog_fields_sha256': hashlib.sha256(CATALOG.read_bytes()).hexdigest(),
        'no_historical_prime_status_used': True,
    }
    out = AUDIT / 'invariant_products/alternating_closure_certificates.json'
    out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': result['all_pass'],
                      'diagrams': [{k: d[k] for k in ('name','crossings','cyclic_over_under_alternating','projection_connected','minimum_edge_cut_over_all_proper_vertex_subsets','no_two_edge_cut')} for d in result['diagrams']],
                      'output': str(out)}, indent=2))


if __name__ == '__main__':
    main()
