"""Stage 1: build the counting requests for every planar Atlas record and all 8 images.

usage: hcount_requests.py H_CURVE_DIR SITE_DATA_DIR OUT_JSONL [WORKERS]
Uses the functions of the 107-pair package (verify.py) unchanged.
"""
import json, os, sys, traceback
from multiprocessing import Pool
from pathlib import Path

H = Path(sys.argv[1]).resolve()
os.chdir(H)
sys.path.insert(0, str(H))
import verify  # noqa: E402  (reads inputs.json of the package, runs nothing)


def one(task):
    rid, g, code = task
    try:
        v = verify.geometry(rid, g, code)
        rows = list(verify.request(v))
        text = '\n'.join(' '.join(map(str, r)) for r in rows) + '\n'
        return dict(id=rid, g=g, ok=True, seeds=rows[0][6], zero=rows[0][1], request=text)
    except Exception as e:  # recorded, never hidden
        return dict(id=rid, g=g, ok=False, error=type(e).__name__ + ': ' + str(e)[:200],
                    where=traceback.format_exc().strip().split('\n')[-3][:200])


def main():
    data = Path(sys.argv[2])
    out = Path(sys.argv[3])
    workers = int(sys.argv[4]) if len(sys.argv) > 4 else 8
    tasks = []
    for f in ('planar-through-5.json', 'planar-six.json'):
        for r in json.loads((data / f).read_text())['records']:
            gs = r['gauss']
            code = dict(gauss=' '.join(map(str, gs['visits'])), signs=gs['signs'],
                        exterior=' '.join(map(str, gs['exterior'])))
            tasks += [(r['id'], g, code) for g in range(8)]
    print('tasks', len(tasks), flush=True)
    with Pool(workers) as pool, out.open('w') as fh:
        for i, res in enumerate(pool.imap(one, tasks, chunksize=16)):
            fh.write(json.dumps(res) + '\n')
            if i % 5000 == 0:
                print(i, flush=True)


if __name__ == '__main__':
    main()
