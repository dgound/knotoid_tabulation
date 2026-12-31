"""Record, for every planar Atlas entry, the type of its image in S^2.

The arrow polynomial of the diagram is evaluated in S^2 with Knoto-ID, the
exterior region being forgotten. The image is

  trivial  if the polynomial is 1,
  proper   if the polynomial contains a variable L_i,
  knot     otherwise.

The first and the third case use the classification in S^2 up to six
crossings: no prime entry of the spherical catalogue has polynomial 1 and no
proper one has a polynomial without L_i, and the polynomial is multiplicative.
The script checks both facts on the spherical dataset before writing.

usage: python tools/spherical_image.py --site site
       (run with the Python of the environment that provides knotoID_cpp)
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'h_count'))
import sphere_arrow_batch as sab
from arrow_polynomial import parse_polynomial
from apply_to_site import dump


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--site', type=Path, required=True)
    p.add_argument('--extension-dir', default='/opt/anaconda3/envs/knoodle/lib/python3.10/site-packages')
    a = p.parse_args()
    sab.load_extension(a.extension_dir)
    one = parse_polynomial('+ 1')
    code = lambda r: ' '.join(map(str, r['gauss']['visits'])) + '\t' + r['gauss']['signs']
    datasets = json.loads((a.site / 'data/manifest.json').read_text())['datasets']
    for d in datasets:
        if d['space'] != 'spherical':
            continue
        for r in json.loads((a.site / 'data' / d['path']).read_text())['records']:
            text = sab.eval_code(code(r))
            key = parse_polynomial(text)
            assert key == parse_polynomial(r['invariants']['arrow']['value']), r['id']
            assert key != one, r['id']
            assert ('L' in text) != r['knotType'], r['id']
    counts = {}
    for d in datasets:
        if d['space'] != 'planar':
            continue
        path = a.site / 'data' / d['path']
        raw = path.read_text(encoding='utf-8')
        obj = json.loads(raw)
        compact = dump(path, obj, True) == raw
        assert compact or dump(path, obj, False) == raw, f'unexpected layout of {path}'
        for r in obj['records']:
            text = sab.eval_code(code(r))
            image = 'trivial' if parse_polynomial(text) == one else 'proper' if 'L' in text else 'knot'
            assert not r['knotType'] or image == 'knot', r['id']
            assert not r['sphericalRepresentative'] or r['knotType'] or image == 'proper', r['id']
            r['sphericalImage'] = image
            counts[image] = counts.get(image, 0) + 1
        path.write_text(dump(path, obj, compact), encoding='utf-8')
    print(counts)


if __name__ == '__main__':
    main()
