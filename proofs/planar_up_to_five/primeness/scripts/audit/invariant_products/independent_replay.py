#!/usr/bin/env python3
"""Independent exact Laurent arithmetic replay from saved invariant text.

Does not import the repository polynomial parser and does not access the large
frontier source. It reuses only saved factor/product invariant records.
"""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))

import re

AUDIT = AUDIT
OUT = AUDIT / 'invariant_products'
TERM_SPLIT = re.compile(r'\s+([+-])\s+')
VARIABLE = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)(?:\^\((-?\d+)\))?$')
INTEGER = re.compile(r'^-?\d+$')
RATIONAL = re.compile(r'^\((-?\d+)/([1-9]\d*)\)$')


def parse_exact(text):
    s = text.strip()
    if not s:
        raise ValueError('empty polynomial')
    if s == '0':
        return {}
    first = 1
    if s.startswith(('+ ', '- ')):
        first = 1 if s[0] == '+' else -1
        s = s[2:].strip()
    parts = TERM_SPLIT.split(s)
    out = {}
    sign = first
    i = 0
    while i < len(parts):
        if i + 1 < len(parts) and parts[i] in ('+', '-'):
            sign = 1 if parts[i] == '+' else -1
            i += 1
        term = parts[i].strip()
        i += 1
        coefficient = Fraction(1)
        coefficient_seen = False
        powers = {}
        for item in term.split('*'):
            item = item.strip()
            if INTEGER.fullmatch(item):
                if coefficient_seen:
                    raise ValueError(f'multiple numeric factors in {term!r}')
                coefficient = Fraction(int(item))
                coefficient_seen = True
                continue
            rat = RATIONAL.fullmatch(item)
            if rat:
                if coefficient_seen:
                    raise ValueError(f'multiple numeric factors in {term!r}')
                coefficient = Fraction(int(rat.group(1)), int(rat.group(2)))
                coefficient_seen = True
                continue
            var = VARIABLE.fullmatch(item)
            if not var:
                raise ValueError(f'unrecognized Laurent factor {item!r}')
            name, exponent = var.group(1), int(var.group(2) or '1')
            powers[name] = powers.get(name, 0) + exponent
        mono = tuple(sorted((name, exp) for name, exp in powers.items() if exp))
        out[mono] = out.get(mono, Fraction(0)) + sign * coefficient
        sign = 1
    return {mono: coeff for mono, coeff in out.items() if coeff}


def times_v(poly):
    out = {}
    for mono, coeff in poly.items():
        powers = dict(mono)
        powers['v'] = powers.get('v', 0) + 1
        out[tuple(sorted((name, exp) for name, exp in powers.items() if exp))] = coeff
    return out


def multiply(left, right):
    out = {}
    for ma, ca in left.items():
        for mb, cb in right.items():
            powers = dict(ma)
            for name, exp in mb:
                powers[name] = powers.get(name, 0) + exp
            mono = tuple(sorted((name, exp) for name, exp in powers.items() if exp))
            out[mono] = out.get(mono, Fraction(0)) + ca * cb
    return {mono: coeff for mono, coeff in out.items() if coeff}


def key(row):
    d = row['exact_fields'] if 'exact_fields' in row else row
    return (tuple(map(int, d['gauss_code'].split())), d['crossing_signs'],
            tuple(sorted(map(int, d['exterior_arcs'].split()))))


def main():
    factor_rows = {}
    for line in (AUDIT / 'inventory/factor_invariants.jsonl').open():
        r = json.loads(line)
        factor_rows[key(r)] = r
    product_polys = {key(r['product']): r['DBC'] for r in map(json.loads, (OUT / 'product_invariants.jsonl').open())}
    counts = Counter()
    placements = Counter()
    failures = {'prefix': [], 'local_knot': []}
    total = 0
    for category, filename in [('prefix', 'products_through5.jsonl'),
                               ('local_knot', 'local_knot_insertions_through5.jsonl')]:
        path = AUDIT / 'cuts' / filename
        for line_no, line in enumerate(path.open(), 1):
            r = json.loads(line)
            p = key(r['product'])
            a = key(r['factor_a'] if category == 'prefix' else r['host'])
            b = key(r['factor_b'] if category == 'prefix' else r['inserted_long_knot'])
            pa = parse_exact(factor_rows[a]['dbc_jones'])
            pb = parse_exact(factor_rows[b]['dbc_jones'])
            pp = parse_exact(product_polys[p])
            valid = times_v(pp) == multiply(pa, pb)
            counts[(category, 'match' if valid else 'counterexample')] += 1
            if category == 'prefix':
                placements[r['placement']] += 1
            if not valid and len(failures[category]) < 10:
                failures[category].append({'line': line_no, 'product': r['product']})
            total += 1
    result = {
        'method': 'independent regex/Fraction parser and Laurent monomial arithmetic; no repository parser imported',
        'read_frontier_again': False,
        'unique_product_certificates_replayed': total,
        'prefix_matches': counts[('prefix', 'match')],
        'prefix_counterexamples': counts[('prefix', 'counterexample')],
        'prefix_unique_selected_placement_counts': dict(sorted(placements.items())),
        'local_knot_matches': counts[('local_knot', 'match')],
        'local_knot_counterexamples': counts[('local_knot', 'counterexample')],
        'first_counterexamples': failures,
        'claim_tested': 'v*P_DBC(product) == P_DBC(factor A)*P_DBC(factor B)',
        'scope': 'replay of saved invariant strings only; empirical finite data, not a proof of invariant multiplicativity',
        'inputs_sha256': {
            'product_invariants.jsonl': hashlib.sha256((OUT / 'product_invariants.jsonl').read_bytes()).hexdigest(),
            'factor_invariants.jsonl': hashlib.sha256((AUDIT / 'inventory/factor_invariants.jsonl').read_bytes()).hexdigest(),
        },
    }
    (OUT / 'independent_replay.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
