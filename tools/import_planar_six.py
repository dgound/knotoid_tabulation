#!/usr/bin/env python3
"""Import the verified planar six-crossing catalogue and its two polynomials."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

def read_table(path):
    with path.open(encoding='utf-8') as stream:
        yield from csv.DictReader(stream, delimiter='\t')

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def check(condition, message):
    if not condition:
        raise ValueError(message)

def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2) + '\n', encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verification', required=True, type=Path,
                        help='Root of the extracted, verified Zenodo archive')
    parser.add_argument('--evaluated', required=True, type=Path,
                        help='Planar evaluated.tsv from Knoto-ID, before reductions')
    parser.add_argument('--site', type=Path, default=Path('site'))
    args = parser.parse_args()
    data = args.site/'data'
    listing = args.verification/'planar_six_crossings.tsv'
    rows = list(read_table(listing))
    check([r['label'] for r in rows] == [f'6_{i}' for i in range(1,6386)],
          'Missing, reordered or duplicate catalogue numbers')
    keys = {r['extended_gauss_code'].replace('|','\t').encode():r['label'] for r in rows}
    check(len(keys)==len(rows), 'Repeated extended Gauss code')
    proof_table = args.verification/'proofs/primeness/data/planar.tsv'
    proof = {r['name']:r for r in read_table(proof_table)}
    spherical = {r['id']:r for r in json.loads((data/'spherical-through-6.json').read_text())['records']
                 if r['crossings']==6}
    # Stream the evaluator output, retaining only exact matches in the prime list.
    found = {}
    h = hashlib.sha256()
    with args.evaluated.open('rb') as stream:
        header = next(stream)
        h.update(header)
        check(header.split()==b'gauss_code crossing_signs exterior_arcs loop_arrow_polynomial dbc_jones error'.split(),
              'Unexpected evaluator header')
        for ordinal, line in enumerate(stream,1):
            h.update(line)
            fields = line.split(b'\t',3)
            label = keys.get(b'\t'.join(fields[:3]))
            if label:
                loop, dbc, error = fields[3].decode().rstrip('\r\n').split('\t')
                check(not error and loop and dbc and label not in found, f'Invalid evaluator match for {label}')
                found[label] = ordinal, loop, dbc
    check(len(found)==len(rows), 'Incomplete exact match to evaluated diagrams')
    records = []
    assets = []
    for row in rows:
        label, code = row['label'], row['extended_gauss_code']
        ref = proof[label]
        check(code=='|'.join(ref[k] for k in ('word','crossing_signs','exterior_arcs')),
              f'Primeness record mismatch for {label}')
        word, signs, exterior = code.split('|')
        gauss = dict(visits=list(map(int,word.split())), signs=signs, exterior=list(map(int,exterior.split())))
        selected = label in spherical
        check(row['spherical_label']==(label if selected else ''), f'Spherical label mismatch for {label}')
        knot = {0,12}.issubset(gauss['exterior'])
        if selected:
            other = spherical[label]
            check(all(gauss[k]==other['gauss'][k] for k in ('visits','signs'))
                  and knot==other['knotType'], f'Spherical diagram mismatch for {label}')
        check(not knot or selected, f'Unexpected knot-type entry {label}')
        ordinal,loop,dbc = found[label]
        check(dbc.strip()==ref['dbc_jones'].strip(), f'Cover polynomial mismatch for {label}')
        basis = 'Exact Gauss visits, crossing signs and exterior arcs'
        invariants = {k:dict(value=v,source='Knoto-ID 1.4.0',match=basis)
                      for k,v in [('loop_arrow',loop),('dbc',dbc)]}
        diagram = f'assets/planar/{label}.svg'
        assets.append(dict(space='planar',id=label,codeSha256=hashlib.sha256(code.encode()).hexdigest(),
                           svgSha256=digest(args.site/diagram)))
        records.append(dict(id=label,space='planar',crossings=6,status='prime',
                            labelColor='red' if knot else 'blue' if selected else 'black',
                            diagram=diagram,gauss=gauss,invariants=invariants,knotType=knot,
                            sphericalRepresentative=selected,provenance=dict(
                                catalogue=listing.name, notes='Prime planar catalogue, Zenodo 10.5281/zenodo.25616435.',
                                invariantJoin=dict(basis=basis,sourceRow=ordinal))))
    manifest = json.loads((data/'manifest.json').read_text())
    spec = dict(id='planar-six',space='planar',title='Planar catalogue · 6 crossings',
                path='planar-six.json',coverage=dict(minCrossings=6,maxCrossings=6,
                meaning='Prime planar representatives with six crossings, up to all involutions'),
                invariants=next(d['invariants'] for d in manifest['datasets'] if d['id']=='planar-through-5'))
    manifest['datasets'] = [d for d in manifest['datasets'] if d['id']!=spec['id']]
    manifest['datasets'].insert(1,spec)
    write_json(data/spec['path'],dict(schemaVersion=1,records=records))
    write_json(data/'manifest.json',manifest)
    write_json(args.site/'assets/planar-six-provenance.json',assets)
    provenance = json.loads((data/'provenance.json').read_text())
    provenance['sources'].update({
        'planar_six_catalogue':dict(file=listing.name,sha256=digest(listing)),
        'planar_six_proofs':dict(file='proofs/primeness/data/planar.tsv',sha256=digest(proof_table)),
        'planar_six_evaluations':dict(file=args.evaluated.name,sha256=h.hexdigest())})
    notes = provenance['methodNotes']
    for note in [
        'All 6,385 six-crossing planar diagrams match the verified prime representatives and unique Knoto-ID 1.4.0 rows by full extended Gauss code.',
        'The six-crossing planar SVGs use the prescribed outer region. The first 121 signed codes match the spherical catalogue.']:
        if note not in notes:
            notes.append(note)
    reconciliation=provenance['catalogueReconciliation']
    reconciliation['note']='The historical five-crossing catalogue includes 12 candidates. The proof overlay resolves all 12.'
    reconciliation['prime_planar_representatives']={'through_five':1137,'six':len(records),'total':1137+len(records)}
    write_json(data/'provenance.json',provenance)
    print(f'Imported {len(records)} six-crossing prime representatives.')

if __name__=='__main__':
    main()
