#!/usr/bin/env python3
"""Independent bounded verifier for a saved finite DBC-divisibility result.

Reads the saved 859-row result and exact Laurent strings, independently
recomputes divisibility, and checks source/normal codes and component labels by
streaming the generator and aligned labels only through requested row IDs.
No frontier evaluation or repository polynomial parser is used.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import sys

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / 'scripts/audit'
sys.path.insert(0, str(PACKAGE / 'vendor'))

import resource
import sys
import tempfile

from independent_replay import parse_exact


HERE = Path(__file__).resolve().parent
AUDIT = PACKAGE / 'scripts/audit'
ROOT = AUDIT
GENERATOR = ROOT / 'output/lower_crossing_20261003/generator_5_plane.tsv'
LABELS = AUDIT / 'component_labels.tsv'
INPUT = HERE / 'independent_divisibility.json'
DEFAULT_OUTPUT = HERE / 'verified_independent_divisibility.json'
SEED_SOURCES = (
    AUDIT / 'height_closure/verified_closures.json',
    AUDIT / 'height_closure/verified_prime_closures.json',
    HERE / 'alternating_closure_certificates.json',
)
MAX_AS_BYTES = 256 * 1024 * 1024
MAX_CPU_SECONDS = 120
EXPECTED_TESTED = 859
EXPECTED_ENDPOINT_COMPONENTS = 41
MAX_GENERATOR_ROWS = 823904
MAX_REQUESTED_ROW_IDS = 1718
MAX_DENSE_WIDTH = 100_000
MAX_COEFFICIENT_BITS = 100_000


def require_linux_limits() -> dict[str, int]:
    if not sys.platform.startswith('linux'):
        raise RuntimeError(f'Linux required; got {sys.platform}')
    as_soft, as_hard = resource.getrlimit(resource.RLIMIT_AS)
    cpu_soft, cpu_hard = resource.getrlimit(resource.RLIMIT_CPU)
    infinity = resource.RLIM_INFINITY
    if any(v == infinity or v < 0 or v > MAX_AS_BYTES for v in (as_soft, as_hard)):
        raise RuntimeError(f'finite RLIMIT_AS soft/hard <= {MAX_AS_BYTES} required: {(as_soft, as_hard)}')
    if cpu_hard == infinity or cpu_hard < 0 or cpu_hard > MAX_CPU_SECONDS:
        raise RuntimeError(f'finite RLIMIT_CPU hard <= {MAX_CPU_SECONDS} required: {(cpu_soft, cpu_hard)}')
    return {'RLIMIT_AS_soft_bytes': as_soft, 'RLIMIT_AS_hard_bytes': as_hard,
            'RLIMIT_CPU_soft_seconds': cpu_soft, 'RLIMIT_CPU_hard_seconds': cpu_hard}


def exterior(value: object) -> tuple[int, ...]:
    if isinstance(value, str):
        vals = map(int, value.split()) if value.strip() else ()
    elif isinstance(value, list):
        vals = map(int, value)
    else:
        raise ValueError(f'unexpected exterior-arc field: {value!r}')
    result = tuple(sorted(set(vals)))
    return result


def exact_code(row: dict, prefix: str = '') -> tuple[str, str, tuple[int, ...]]:
    d = row[prefix + 'exact_code']
    gc, signs = str(d['gauss_code']).strip(), str(d['crossing_signs']).strip()
    ext = exterior(d['exterior_arcs'])
    tokens = gc.split()
    if not tokens or len(tokens) % 2:
        raise ValueError(f'invalid Gauss word: {gc!r}')
    return gc, signs, ext


def split_v(poly: dict) -> dict[int, dict[int, Fraction]]:
    result: dict[int, dict[int, Fraction]] = {}
    for monomial, coefficient in poly.items():
        powers = dict(monomial)
        vexp = powers.pop('v', 0)
        aexp = powers.pop('A', 0)
        if powers:
            raise ValueError(f'unexpected DBC variables: {powers}')
        bucket = result.setdefault(vexp, {})
        bucket[aexp] = bucket.get(aexp, Fraction(0)) + coefficient
    return {v: {a: c for a, c in terms.items() if c}
            for v, terms in result.items() if any(terms.values())}


def _check_fraction_bits(value: Fraction) -> None:
    if max(abs(value.numerator).bit_length(), value.denominator.bit_length()) > MAX_COEFFICIENT_BITS:
        raise ArithmeticError('coefficient bit bound exceeded')


def divides_a(dividend: dict[int, Fraction], divisor: dict[int, Fraction]) -> bool:
    """Exact Laurent division in Q[A,A^-1] by dense coefficients and bounded loops."""
    p_nonzero = {e: c for e, c in dividend.items() if c}
    q_nonzero = {e: c for e, c in divisor.items() if c}
    if not q_nonzero:
        raise ValueError('zero divisor')
    if not p_nonzero:
        return True
    pmin, qmin = min(p_nonzero), min(q_nonzero)
    pmax, qmax = max(p_nonzero), max(q_nonzero)
    p_width, q_width = pmax - pmin + 1, qmax - qmin + 1
    if max(p_width, q_width) > MAX_DENSE_WIDTH:
        raise ArithmeticError('dense polynomial width bound exceeded')
    p = [Fraction(0)] * p_width
    q = [Fraction(0)] * q_width
    for exponent, coefficient in p_nonzero.items():
        p[exponent - pmin] = coefficient
    for exponent, coefficient in q_nonzero.items():
        q[exponent - qmin] = coefficient
    qdegree = len(q) - 1
    if len(p) < len(q):
        return False
    for shift in range(len(p) - len(q), -1, -1):
        lead = p[shift + qdegree]
        if not lead:
            continue
        factor = lead / q[qdegree]
        _check_fraction_bits(factor)
        for j in range(len(q)):
            p[shift + j] -= factor * q[j]
            _check_fraction_bits(p[shift + j])
    return all(value == 0 for value in p)


def polynomial_divides(original_text: str, normal_text: str) -> tuple[bool, bool]:
    original = split_v(parse_exact(original_text))
    normal = split_v(parse_exact(normal_text))
    normal_is_vq = set(normal) == {1} and bool(normal[1])
    if not normal_is_vq:
        return False, False
    q = normal[1]
    result = all(divides_a(coeffs, q) for coeffs in original.values())
    return True, result


def self_test() -> None:
    one_plus_a_squared = {0: Fraction(1), 2: Fraction(1)}
    one_plus_a = {0: Fraction(1), 1: Fraction(1)}
    square = {0: Fraction(1), 1: Fraction(2), 2: Fraction(1)}
    assert not divides_a(one_plus_a_squared, one_plus_a)
    assert divides_a(square, one_plus_a)
    assert not divides_a({-8: Fraction(1), -6: Fraction(1)}, {-5: Fraction(1), -4: Fraction(1)})
    assert divides_a({-8: Fraction(1), -7: Fraction(2), -6: Fraction(1)}, {-5: Fraction(1), -4: Fraction(1)})
    assert divides_a({}, one_plus_a)
    assert divides_a({-11: Fraction(7)}, {-3: Fraction(1)})
    assert not divides_a({0: Fraction(1)}, one_plus_a)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def certified_seed_names() -> tuple[set[str], dict[str, list[str]]]:
    closure, prime, alternating = [json.loads(path.read_text()) for path in SEED_SOURCES]
    if closure.get('failures') != 0 or closure.get('verified_unknot_closures') != len(closure.get('names', [])):
        raise RuntimeError('verified_closures.json does not report a complete zero-failure set')
    if prime.get('failures') != 0 or prime.get('verified_prime_closure_certificates') != len(prime.get('names', [])):
        raise RuntimeError('verified_prime_closures.json does not report a complete zero-failure set')
    if prime.get('other_closure_polynomial_not_divisible_by_prime_closure') is not True:
        raise RuntimeError('prime-closure bundle does not report its polynomial nondivisibility check')
    if not alternating.get('all_pass') or alternating.get('no_historical_prime_status_used') is not True:
        raise RuntimeError('alternating closure certificate bundle is not verified')
    alt_names = []
    for item in alternating.get('diagrams', []):
        if not (item.get('cyclic_over_under_alternating') and item.get('no_two_edge_cut')
                and item.get('minimum_edge_cut_over_all_proper_vertex_subsets', 0) >= 4):
            raise RuntimeError(f'alternating seed lacks graph-prime certificate: {item.get("name")}')
        alt_names.append(item['name'])
    groups = {
        'verified_unknot_closures': sorted(set(closure['names'])),
        'verified_prime_closures': sorted(set(prime['names'])),
        'alternating_prime_closures': sorted(set(alt_names)),
    }
    all_names = set().union(*(set(v) for v in groups.values()))
    if sum(len(v) for v in groups.values()) != 20 or len(all_names) != 20:
        raise RuntimeError(f'expected 20 distinct independently certified seed names; groups={groups}')
    return all_names, groups


def verify_generator_alignment(rows: list[dict]) -> tuple[dict[int, int], dict[str, object]]:
    requested: dict[int, dict] = {}
    for row in rows:
        for row_id_key, code_key, component_key in (
            ('catalog_row_id', 'catalog_exact_code', 'catalog_component_id'),
            ('normal_row_id', 'normal_exact_code', 'normal_component_id'),
        ):
            row_id = int(row[row_id_key])
            if row_id <= 0 or row_id > MAX_GENERATOR_ROWS:
                raise RuntimeError(f'bad {row_id_key}: {row_id}')
            code = exact_code(row, 'catalog_' if code_key == 'catalog_exact_code' else 'normal_')
            previous = requested.get(row_id)
            record = {'code': code, 'component': int(row[component_key]), 'name': row['name'], 'kind': row_id_key}
            if previous is not None and (previous['code'], previous['component']) != (code, record['component']):
                raise RuntimeError(f'conflicting requested generator row {row_id}: {previous} vs {record}')
            requested[row_id] = record
    maximum = max(requested)
    if len(requested) > MAX_REQUESTED_ROW_IDS:
        raise RuntimeError(f'requested row-ID set too large: {len(requested)} > {MAX_REQUESTED_ROW_IDS}')
    observed_components: dict[str, int] = {}
    matched = 0
    with GENERATOR.open(newline='') as gf, LABELS.open(newline='') as lf:
        gr = iter(csv.reader(gf, delimiter='\t'))
        lr = iter(csv.reader(lf, delimiter='\t'))
        header = next(lr, None)
        if not header or header[0] != 'source_row_id':
            raise RuntimeError(f'unexpected component-label header: {header!r}')
        label0 = next(lr, None)
        if label0 is None or int(label0[0]) != 0:
            raise RuntimeError(f'component label row zero misaligned: {label0!r}')
        for row_id in range(1, maximum + 1):
            fields = next(gr, None)
            label = next(lr, None)
            if fields is None or label is None:
                raise RuntimeError(f'generator/labels ended before requested row {row_id}')
            if len(fields) < 3 or len(label) < 2 or int(label[0]) != row_id:
                raise RuntimeError(f'generator/labels alignment failed at row {row_id}: {fields!r}/{label!r}')
            if row_id not in requested:
                continue
            gc, signs = fields[0].strip(), fields[1].strip()
            ext = exterior(fields[2])
            component = int(label[1])
            wanted = requested[row_id]
            if (gc, signs, ext) != wanted['code']:
                raise RuntimeError(f"exact-code mismatch at generator row {row_id} for {wanted['name']} {wanted['kind']}")
            if component != wanted['component']:
                raise RuntimeError(f"component mismatch at generator row {row_id} for {wanted['name']} {wanted['kind']}: {component} != {wanted['component']}")
            observed_components[f"{wanted['name']}:{wanted['kind']}"] = component
            matched += 1
    if matched != len(requested):
        raise RuntimeError(f'only verified {matched}/{len(requested)} requested generator rows')
    generator_hash = sha256(GENERATOR)
    labels_hash = sha256(LABELS)
    return {row_id: int(record['component']) for row_id, record in requested.items()}, {
        'requested_distinct_row_ids': len(requested), 'maximum_requested_row_id': maximum,
        'generator_rows_streamed': maximum, 'label_row_zero_verified': True,
        'generator_sha256': generator_hash, 'labels_sha256': labels_hash,
    }


def run(input_path: Path, output_path: Path, limits: dict[str, int]) -> dict:
    saved = json.loads(input_path.read_text())
    if saved.get('schema') != 'catalog-dbc-divisibility-v2':
        raise RuntimeError(f"unexpected input schema: {saved.get('schema')!r}")
    counts = saved.get('source_counts_and_hashes', {})
    required_source_counts = {
        'catalogue_rows': 1137,
        'excluded_catalogue_entries': 278,
        'retained_catalogue_entries': EXPECTED_TESTED,
        'frontier_rows_scanned': 823904,
        'generator_rows_aligned': 823904,
        'endpoint_catalog_rows': EXPECTED_ENDPOINT_COMPONENTS,
    }
    for key, expected in required_source_counts.items():
        if counts.get(key) != expected:
            raise RuntimeError(f'saved source count {key}={counts.get(key)!r}; expected {expected}')
    rows = saved.get('results')
    if not isinstance(rows, list) or len(rows) != EXPECTED_TESTED or saved.get('tested_entries') != EXPECTED_TESTED:
        raise RuntimeError(f'expected exactly {EXPECTED_TESTED} result rows')
    names = [row.get('name') for row in rows]
    if len(set(names)) != EXPECTED_TESTED:
        raise RuntimeError('catalogue result names are not unique')
    originals = [exact_code(row, 'catalog_') for row in rows]
    if len(set(originals)) != EXPECTED_TESTED:
        raise RuntimeError('expected 859 unique original exact codes')
    original_components = [int(row['catalog_component_id']) for row in rows]
    if len(set(original_components)) != EXPECTED_TESTED:
        raise RuntimeError('expected 859 unique original source components')

    endpoint_rows: list[dict] = []
    for row, code in zip(rows, originals):
        crossings = len(code[0].split()) // 2
        if 0 in code[2] or 2 * crossings in code[2]:
            endpoint_rows.append(row)
    endpoint_components = {int(row['catalog_component_id']) for row in endpoint_rows}
    if len(endpoint_components) != EXPECTED_ENDPOINT_COMPONENTS:
        raise RuntimeError(f'expected {EXPECTED_ENDPOINT_COMPONENTS} distinct exterior-endpoint source components, found {len(endpoint_components)}')

    row_component_map, source_check = verify_generator_alignment(rows)
    if counts.get('generator_sha256') != source_check['generator_sha256']:
        raise RuntimeError('streamed generator hash differs from saved source hash')
    if counts.get('labels_sha256') != source_check['labels_sha256']:
        raise RuntimeError('component-label hash differs from saved source hash')

    seed_names, seed_groups = certified_seed_names()
    if set(saved.get('seed_independently_certified_names', [])) != seed_names:
        raise RuntimeError('saved seed name list differs from the three verified certificate sources')
    by_name = {row['name']: row for row in rows}
    seed_mapped = seed_names & set(by_name)
    seed_unmapped = seed_names - seed_mapped
    if seed_unmapped:
        raise RuntimeError(f'independently certified names missing from 859 rows: {sorted(seed_unmapped)}')
    if len(seed_mapped) != int(saved.get('seed_mapped_name_count', -1)):
        raise RuntimeError('saved mapped seed count disagrees with independently derived seed names')
    if sorted(seed_unmapped) != sorted(saved.get('seed_unmapped_names', [])):
        raise RuntimeError('saved unmapped seed names disagree with independently derived seed names')
    if len(seed_unmapped) != int(saved.get('seed_unmapped_name_count', -1)):
        raise RuntimeError('saved unmapped seed count disagrees with independently derived seed names')
    seed_components = {int(by_name[name]['catalog_component_id']) for name in seed_names}
    if sorted(seed_components) != sorted(saved.get('seed_source_component_ids', [])):
        raise RuntimeError('saved seed source component IDs disagree with independently matched rows')
    if sorted(seed_components & endpoint_components) != sorted(saved.get('seed_source_components_matching_endpoint_components', [])):
        raise RuntimeError('saved seed/endpoint source-component intersection disagrees')

    crossing_counts: Counter[str] = Counter()
    divisible_names: list[str] = []
    nondivisible_names: list[str] = []
    seed_nondivisible: list[str] = []
    seed_normal_matches: list[str] = []
    endpoint_normal_matches: list[str] = []
    conditional_nondivisible: list[str] = []
    nondivisible_by_normal_component: dict[int, list[str]] = defaultdict(list)
    endpoint_names_by_component: dict[int, list[str]] = defaultdict(list)
    for row in endpoint_rows:
        endpoint_names_by_component[int(row['catalog_component_id'])].append(row['name'])
    unresolved: list[dict] = []
    for row in rows:
        name = row['name']
        original_code = exact_code(row, 'catalog_')
        normal_code = exact_code(row, 'normal_')
        crossing_counts[str(len(original_code[0].split()) // 2)] += 1
        if not row.get('normal_exact_code') or row.get('catalog_error') or row.get('normal_error'):
            unresolved.append({'name': name, 'reason': 'missing exact code or DBC error'})
            continue
        if normal_code[0] != original_code[0] or normal_code[1] != original_code[1] or 0 not in normal_code[2]:
            unresolved.append({'name': name, 'reason': 'normal code does not preserve word/signs or include arc 0'})
            continue
        good_normal, divisible = polynomial_divides(row['original_dbc'], row['normal_dbc_Q'])
        if not good_normal:
            unresolved.append({'name': name, 'reason': 'normal DBC is not exactly v*Q(A)'})
            continue
        if row.get('normal_is_v_times_Q') is not True:
            raise RuntimeError(f'saved normal_is_v_times_Q flag disagrees for {name}')
        if bool(row.get('seed_independently_certified_prime_name')) != (name in seed_names):
            raise RuntimeError(f'saved seed membership flag disagrees with certificate sources for {name}')
        if divisible != bool(row['dbc_divisible_by_Q']):
            raise RuntimeError(f'independent dense division disagrees with saved boolean for {name}')
        if divisible:
            divisible_names.append(name)
        else:
            nondivisible_names.append(name)
            nondivisible_by_normal_component[int(row['normal_component_id'])].append(name)
            if name in seed_names:
                seed_nondivisible.append(name)
        normal_component = int(row['normal_component_id'])
        if normal_component in seed_components:
            seed_normal_matches.append(name)
            if name not in seed_names and not divisible:
                conditional_nondivisible.append(name)
        computed_endpoint_match = normal_component in endpoint_components
        if computed_endpoint_match:
            endpoint_normal_matches.append(name)
        if bool(row.get('normal_component_matches_one_of_41_endpoint_catalog_entries')) != computed_endpoint_match:
            raise RuntimeError(f'saved endpoint-component match disagrees for {name}')
        expected_endpoint_names = sorted(endpoint_names_by_component.get(normal_component, []))
        if sorted(row.get('endpoint_catalog_names_for_normal_component', [])) != expected_endpoint_names:
            raise RuntimeError(f'saved endpoint names by normal component disagree for {name}')

    if unresolved:
        raise RuntimeError(f'unresolved rows in saved result: {unresolved[:10]}')
    if len(divisible_names) != int(saved['divisible_count']) or len(nondivisible_names) != int(saved['nondivisible_count']):
        raise RuntimeError('saved top-level divisibility totals disagree with independent recomputation')
    if int(saved['endpoint_component_count']) != len(endpoint_components):
        raise RuntimeError('saved endpoint component count disagrees with independent recomputation')

    expected_nondiv_by_component = {str(k): sorted(v) for k, v in sorted(nondivisible_by_normal_component.items())}
    saved_nondiv_by_component = {str(k): sorted(v) for k, v in saved.get('nondivisible_names_by_normal_component', {}).items()}
    if expected_nondiv_by_component != saved_nondiv_by_component:
        raise RuntimeError('saved nondivisible name/component grouping disagrees with independent recomputation')
    expected_conditional = sorted(conditional_nondivisible)
    if expected_conditional != sorted(saved.get('conditional_nondivisible_names', [])):
        raise RuntimeError('saved conditional nondivisible names disagree with independently derived seed components')
    if sorted(seed_nondivisible) != sorted(saved.get('seed_nondivisible_names', [])):
        raise RuntimeError('saved seed nondivisible names disagree with independent recomputation')

    result = {
        'schema': 'independent-catalog-dbc-divisibility-verification-v1',
        'verified': True,
        'method': 'independent_replay.py regex parser plus dense Fraction coefficient vectors and fixed descending long-division loops; no frontier polynomial recomputation or active divisibility parser',
        'claim_scope': 'Finite saved catalogue-data verification only. Nondivisibility may support only the stated conditional screen; this verifier makes no new topological primeness claim.',
        'input_sha256': sha256(input_path),
        'generator_and_label_source_check': source_check,
        'resource_limits': limits,
        'totals': {
            'tested_entries': len(rows), 'unique_original_exact_codes': len(set(originals)),
            'unique_original_source_components': len(set(original_components)),
            'divisible_count': len(divisible_names), 'nondivisible_count': len(nondivisible_names),
            'endpoint_source_component_count': len(endpoint_components),
            'normal_component_endpoint_match_count': len(endpoint_normal_matches),
            'normal_component_seed_match_count': len(seed_normal_matches),
            'crossing_counts': dict(sorted(crossing_counts.items(), key=lambda item: int(item[0]))),
        },
        'seed_name_sources': seed_groups,
        'seed_names_union': sorted(seed_names),
        'seed_mapped_count': len(seed_mapped), 'seed_unmapped_names': sorted(seed_unmapped),
        'seed_source_component_ids': sorted(seed_components),
        'seed_source_components_matching_endpoint_components': sorted(seed_components & endpoint_components),
        'names_by_criterion': {
            'divisible': sorted(divisible_names),
            'nondivisible': sorted(nondivisible_names),
            'independently_certified_seed_nondivisible': sorted(seed_nondivisible),
            'normal_component_matches_a_seed_source_component': sorted(seed_normal_matches),
            'normal_component_matches_an_endpoint_source_component': sorted(endpoint_normal_matches),
            'conditional_nondivisible_nonseed_names': expected_conditional,
            'nondivisible_by_normal_component': expected_nondiv_by_component,
        },
        'unresolved': unresolved,
        'verification_checks': {
            'all_original_and_normal_exact_codes_match_generator_rows': True,
            'all_component_ids_match_streamed_labels': True,
            'label_row_zero_alignment_checked': True,
            'all_normal_codes_preserve_gauss_word_and_signs_and_include_arc_0': True,
            'all_normal_DBCs_are_v_times_nonzero_Q_A': True,
            'all_saved_divisibility_booleans_recomputed': True,
            'all_top_level_totals_and_name_groupings_recomputed': True,
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=output_path.name + '.', suffix='.tmp', dir=output_path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_name, output_path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args(argv)
    limits = require_linux_limits()
    if args.self_test:
        self_test()
        print(json.dumps({'self_test': 'passed', 'resource_limits': limits}, sort_keys=True), flush=True)
        return 0
    self_test()
    print('DIVISION_SELF_TEST passed', flush=True)
    result = run(args.input, args.output, limits)
    print(json.dumps({'verified': result['verified'], 'totals': result['totals'],
                      'output': str(args.output)}, sort_keys=True), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
