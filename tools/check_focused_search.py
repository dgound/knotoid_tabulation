#!/usr/bin/env python3
"""Replay and restart regression checks for the GCS3 focused search."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--legacy-verifier', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    binary_sha = sha(binary)
    log = []

    def run(argv, ok=True):
        result = subprocess.run([str(x) for x in argv], capture_output=True, text=True)
        log.append({'argv': list(map(str, argv)), 'exit_code': result.returncode,
                    'stdout': result.stdout, 'stderr': result.stderr})
        assert (result.returncode == 0) == ok, log[-1]
        return result

    manifest = out/'jobs.tsv'
    a = '-1 -2 3 2 -4 5 1 -5 4 -3|-++--|2 3 10'
    b = '-1 -2 3 2 -4 5 1 -5 4 -3|-++--|0 6 7'
    manifest.write_text('job_id\tsource_gc\ttarget_gc\n'
        'r1\t-1 1|-|0 1 2\t||0\n'
        'sym\t-1 1|-|0 1 2\t-1 1|+|0 1 2\n'
        'r2\t-1 1|-|0 1 2\t-1 -2 1 2 -3 3|+--|1 2 4 5 6\n'
        'r3\t-1 -2 -3 1 4 3 5 -5 2 -4|--++-|7\t-1 -2 -3 1 4 5 2 3 -5 -4|-+-+-|2 7\n'
        f'known\t{a}\t{b}\n')
    checks = []
    for job, cap in [('r1', 1), ('sym', 1), ('r2', 3), ('r3', 5)]:
        cert = out/f'{job}.tsv'
        run([binary, manifest, job, cap, 1000, out/f'{job}.gcs3', cert])
        assert cert.read_text().startswith(f'connected\t{job}\t')
        run([binary, '--verify', manifest, job, cert])
        if args.legacy_verifier:
            run([args.legacy_verifier.resolve(), '--verify', manifest, job, cert])
        checks.append(f'{job}: replay passed')

    corrupt = out/'corrupt.tsv'
    rows = (out/'r1.tsv').read_text().splitlines()
    step = next(i for i, row in enumerate(rows) if row.startswith('step\t'))
    fields = rows[step].split('\t'); fields[5] = fields[3]
    rows[step] = '\t'.join(fields)
    corrupt.write_text('\n'.join(rows)+'\n')
    run([binary, '--verify', manifest, 'r1', corrupt], ok=False)
    corrupt.write_text((out/'sym.tsv').read_text().replace('reverse_mirror', 'identity'))
    run([binary, '--verify', manifest, 'sym', corrupt], ok=False)
    wrong_outside = out/'wrong_outside.tsv'
    wrong_outside.write_text('job_id\tsource_gc\ttarget_gc\nr1\t-1 1|-|1\t||0\n')
    run([binary, '--verify', wrong_outside, 'r1', out/'r1.tsv'], ok=False)
    checks.append('corrupt move, wrong symmetry, different exterior: rejected')

    def search(cp, cap, budget, resume=False, ok=True):
        return run([binary, manifest, 'known', cap, budget, cp, out/'last.tsv']
                   + (['--resume'] if resume else []), ok=ok)

    # The resumed scheduler must produce the same nodes and cursors as an
    # uninterrupted run, including the partial parent and depth-burst state.
    direct, split = out/'direct.gcs3', out/'split.gcs3'
    search(direct, 9, 3000)
    search(split, 9, 500)
    search(split, 9, 3000, resume=True)
    def normalized(path):
        lines = path.read_text().splitlines()
        return ([x for x in lines if not x.startswith('E\t')],
                sorted(x for x in lines if x.startswith('E\t')))
    assert normalized(direct) == normalized(split)
    assert sum(x.startswith('N\t') for x in direct.read_text().splitlines()) == 3000
    before = sha(split)
    search(split, 9, 2999, resume=True, ok=False)
    assert sha(split) == before
    checks.append('split/uninterrupted 3000-state runs identical; lower budget rejected')

    capcp = out/'cap.gcs3'
    search(capcp, 5, 2)
    search(capcp, 6, 1000, resume=True)
    assert (out/'last.tsv').read_text().startswith('cap_exhausted\tknown\t')
    search(capcp, 7, 2000, resume=True)
    assert (out/'last.tsv').read_text().startswith('state_budget\tknown\t2000\t7')
    checks.append('crossing-cap increase resumes and resets deferred choices')

    badcp = out/'duplicate.gcs3'
    rows = split.read_text().splitlines()
    root = next(x.split('\t')[6] for x in rows if x.startswith('N\tL\t0\t'))
    i = next(i for i, x in enumerate(rows) if x.startswith('N\tL\t1\t'))
    fields = rows[i].split('\t'); fields[6] = root
    rows[i] = '\t'.join(fields); badcp.write_text('\n'.join(rows)+'\n')
    search(badcp, 9, 3000, resume=True, ok=False)
    checks.append('duplicate orbit in checkpoint rejected')
    assert sha(binary) == binary_sha
    result = {'binary_sha256': binary_sha, 'checks': checks, 'commands': log,
              'status': 'passed'}
    (out/'review.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({'binary_sha256': binary_sha, 'checks': checks, 'status': 'passed'}, indent=2))


if __name__ == '__main__':
    main()
