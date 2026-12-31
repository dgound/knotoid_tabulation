"""Set the record fields of the Atlas datasets.

Removes the W1/W2 signatures and the restricted S5/S6 counts, adds the writhe
to every record and the H-count invariant to every planar record. The manifest
and its partition keys are left unchanged.

usage: python3 tools/h_count/apply_to_site.py --site site --h-count tools/h_count/h_count.tsv
"""
import argparse, csv, json
from pathlib import Path

REMOVED = ('w1', 'w2', 's5', 's5_reverse', 's6', 's6_reverse')
AFTER = {'planar': 'dbc', 'spherical': 'arrow'}
H_SOURCE = 'H-curve count; tools/h_count'
H_TEXT = ('Sum of the S₆ counts of the H-curve over the eight images under mirror, '
          'symmetry and reversion. An invariant of planar knotoids up to all involutions.')


def dump(path, obj, compact):
    if compact:  # one record per line, as written by import_planar_six.py
        head = {k: v for k, v in obj.items() if k != 'records'}
        text = json.dumps(head, separators=(',', ':'))[:-1] + ',"records":[\n'
        text += ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in obj['records']) + '\n]}\n'
    else:
        text = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
    return text


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--site', type=Path, required=True)
    p.add_argument('--h-count', type=Path, required=True)
    a = p.parse_args()
    table = {r['id']: r for r in csv.DictReader(a.h_count.open(), delimiter='\t')}
    for descriptor in json.loads((a.site / 'data/manifest.json').read_text())['datasets']:
        path = a.site / 'data' / descriptor['path']
        raw = path.read_text(encoding='utf-8')
        obj = json.loads(raw)
        compact = dump(path, obj, True) == raw
        assert compact or dump(path, obj, False) == raw, f'unexpected layout of {path}'
        for r in obj['records']:
            space = r['space']
            signs = r['gauss']['signs']
            assert set(signs) <= {'+', '-'}
            added = {'writhe': {'label': 'Writhe', 'value': str(signs.count('+') - signs.count('-')),
                                'description': 'Sum of the crossing signs of the displayed diagram.',
                                'source': 'Crossing signs of this record'}}
            if space == 'planar':
                row = table[r['id']]
                terms = [int(row[f'N_{g}']) for g in range(8)]
                assert sum(terms) == int(row['I'])
                added['h_count'] = {'label': 'H-count invariant', 'value': row['I'], 'description': H_TEXT,
                                    'source': H_SOURCE, 'tex': f"{int(row['I']):,}".replace(',', r'\,'),
                                    'terms': terms}
            old = r['invariants']
            new = {}
            for key, item in old.items():
                if key in REMOVED or key in added:
                    continue
                new[key] = item
                if key == AFTER[space]:
                    new.update(added)
            assert all(k in new for k in added)
            r['invariants'] = new
        path.write_text(dump(path, obj, compact), encoding='utf-8')
        print(path.name, len(obj['records']), 'records')


if __name__ == '__main__':
    main()
