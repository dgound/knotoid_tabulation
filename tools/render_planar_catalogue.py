#!/usr/bin/env python3
"""Draw planar catalogue entries from extended Gauss codes with knotoid_plot."""
import argparse
import csv
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import sys

def point(p):
    return f'{p[0]},{p[1]}'

def offset(p, q, distance):
    return tuple(x + distance * ((y > x) - (y < x)) for x, y in zip(p, q))

def draw(label, diagram, layout):
    # The validated unit grid separates nonincident segments. Fillets stay
    # inside disjoint squares of radius .32 about the bends.
    paths = {i: [(round(100*x), -round(100*y)) for x,y in line]
             for i,line in layout.polylines.items()}
    xs, ys = zip(*(p for line in paths.values() for p in line))
    box = (min(xs)-46, min(ys)-46, max(xs)-min(xs)+92, max(ys)-min(ys)+92)
    for i, visit in enumerate(diagram.code):
        if visit < 0:
            paths[i][-1] = offset(paths[i][-1], paths[i][-2], 20)
            paths[i+1][0] = offset(paths[i+1][0], paths[i+1][1], 20)
    cmds = []
    for i in range(len(paths)):
        line = paths[i]
        cmds.append('M'+point(line[0]))
        for a,b,c in zip(line, line[1:], line[2:]):
            cmds.append('L'+point(offset(b,a,32))+'Q'+point(b)+' '+point(offset(b,c,32)))
        cmds.append('L'+point(line[-1]))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+' '.join(map(str,box))+'">\n'
            f'<title>Planar knotoid {label}</title>\n'
            '<path fill="none" stroke="black" stroke-width="9" stroke-linecap="round" d="'
            + ''.join(cmds) + '"/>\n'
            + ''.join(f'<circle cx="{x}" cy="{y}" r="14"/>\n'
                      for x,y in (paths[0][0],paths[len(paths)-1][-1])) + '</svg>\n')

def render(job):
    from tools.knotoid_plot.layout import layout_diagram, validate_layout, Layout
    from tools.knotoid_plot.model import Diagram
    label, code, output, cache = job
    try:
        w, signs, exterior = code.split('|')
        if set(signs) - {'+', '-'}:
            raise ValueError('invalid crossing signs')
        diagram = Diagram(tuple(map(int,w.split())), tuple(1 if s=='+' else -1 for s in signs),
                          tuple(map(int,exterior.split())))
        diagram.check_planar()
        file = cache / (label+'.json') if cache else None
        if file and file.exists():
            raw = json.loads(file.read_text())
            layout = Layout({int(k):list(map(tuple,v)) for k,v in raw['polylines'].items()},
                            {int(k):v for k,v in raw['bends'].items()})
            validate_layout(diagram,layout)
        else:
            layout = layout_diagram(diagram, time_limit=15)
            if file:
                file.write_text(json.dumps(dict(polylines=layout.polylines,bends=layout.bends)))
        (output/(label+'.svg')).write_text(draw(label,diagram,layout))
    except Exception as exc:
        return label, str(exc)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalogue', type=Path)
    p.add_argument('--research-root', type=Path, required=True)
    p.add_argument('--output', type=Path, default=Path('site/assets/planar'))
    p.add_argument('--layout-cache', type=Path)
    p.add_argument('--workers', type=int, default=4)
    args = p.parse_args()
    for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
        os.environ[k]='1'
    sys.path.insert(0,str(args.research_root.resolve()))
    args.output.mkdir(parents=True,exist_ok=True)
    if args.layout_cache:
        args.layout_cache.mkdir(parents=True,exist_ok=True)
    with args.catalogue.open() as f:
        jobs = [(r['label'],r['extended_gauss_code'],args.output,args.layout_cache)
                for r in csv.DictReader(f, delimiter='\t')]
    labels = {j[0] for j in jobs}
    if len(labels)!=len(jobs) or any(not re.fullmatch('[0-9]+_[0-9]+',s) for s in labels):
        p.error('expected unique catalogue numbers')
    errors = []
    with ProcessPoolExecutor(args.workers) as pool:
        for i, error in enumerate(pool.map(render,jobs,chunksize=4),1):
            if error:
                print(error,flush=True)
                errors.append(error)
            if i%250==0 or i==len(jobs):
                print(f'{i}/{len(jobs)} checked, {len(errors)} errors',flush=True)
    if errors:
        raise SystemExit(1)

if __name__=='__main__':
    main()
