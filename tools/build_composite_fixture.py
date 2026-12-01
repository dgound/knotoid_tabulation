#!/usr/bin/env python3
"""Build small Rust regression fixtures from supplied factor invariants.

The verifier routines independently recover planar factor exteriors. Only a
few first-seen certificates are retained, keeping the face cache bounded.
Product codes are used only as geometry test inputs, not as classifier labels.
"""
import argparse
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "proofs/planar_up_to_five/primeness/scripts/audit"
ARCHIVE = ROOT / "proofs/planar_up_to_five/primeness/data/fixtures.tar.gz"
sys.path.insert(0, str(AUDIT))
sys.path.insert(0, str(ROOT / "proofs/planar_up_to_five/primeness/vendor"))
import verify_products
import verify_local_knots
from tools.lower_crossing.polynomials import GaussDiagram, involution_images

HEADER = "gauss_code\tcrossing_signs\texterior_arcs\tloop_arrow_key\tdbc_key\n"

def norm(record):
    code, signs, ext = record
    labels, out, new_signs = {}, [], []
    for x in code:
        old = abs(x)
        if old not in labels:
            labels[old] = len(labels) + 1
            new_signs.append(signs[old - 1])
        out.append(labels[old] * (1 if x > 0 else -1))
    return tuple(out), tuple(new_signs), tuple(sorted(set(ext)))

def fields(record):
    c, s, e = record
    return " ".join(map(str,c)), "".join("+" if x == 1 else "-" for x in s), " ".join(map(str,e))

def key_fields(f):
    return (tuple(map(int, f["gauss_code"].split())), tuple(1 if x == "+" else -1 for x in f["crossing_signs"]), tuple(map(int, f["exterior_arcs"].split())))

def load_source(path):
    lines = path.read_text().splitlines()
    source_hash = lines[1].split("=",1)[1]
    header = lines[3].split("\t")
    certified, rows = {}, {}
    for line in lines[4:]:
        f = dict(zip(header, line.split("\t")))
        k = norm(key_fields(f))
        nontrivial = f["loop_arrow_key"] != "1=1/1" or f["dbc_key"] != "v^1=1/1"
        certified[k] = nontrivial
        rows[k] = line
    return source_hash, certified, rows

def symmetry_orbit(record):
    code, signs, ext = record
    diagram = GaussDiagram(code, signs, ext)
    return {norm((image.diagram.crossings, image.diagram.signs, image.diagram.exterior_arcs))
            for image in involution_images(diagram)}

def records(tar, suffix):
    member = next(n for n in tar.getnames() if n.endswith("/" + suffix))
    with tar.extractfile(member) as f:
        for line in f:
            yield json.loads(line)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--factor-data", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, default=ROOT / "tests/fixtures")
    ap.add_argument("--per-kind", type=int, default=2)
    args = ap.parse_args()
    digest, certified, all_factor_rows = load_source(args.factor_data)
    picked = {"closed_prefix": [], "internal_block": []}
    seen = set()
    with tarfile.open(ARCHIVE, "r:gz") as tar:
        for row in records(tar, "products_through5.jsonl"):
            a, b, p = (verify_products.key(row[x]) for x in ("factor_a", "factor_b", "product"))
            a, b, p = norm(a), norm(b), norm(p)
            if not (certified.get(a, False) and certified.get(b, False)): continue
            cut = len(a[0])
            if not (0 < cut < len(p[0])): continue
            if {abs(x) for x in p[0][:cut]} & {abs(x) for x in p[0][cut:]}: continue
            if verify_products.restrict_to_factor(p, cut, True) != a or verify_products.restrict_to_factor(p, cut, False) != b: continue
            if not (len(a[0]) in a[2] or 0 in b[2]): continue
            if p in seen: continue
            seen.add(p)
            picked["closed_prefix"].append((p, 0, cut, a, b))
            if len(picked["closed_prefix"]) >= args.per_kind: break
        verify_products.faces.cache_clear()
        for row in records(tar, "local_knot_insertions_through5.jsonl"):
            a, b, p = (verify_products.key(row[x]) for x in ("host", "inserted_long_knot", "product"))
            a, b, p = norm(a), norm(b), norm(p)
            if not (certified.get(a, False) and certified.get(b, False)): continue
            i, j, n = row["insert_arc"], row["insert_arc"] + len(b[0]), len(p[0])
            if not (0 < i < j < n): continue
            if 0 not in b[2] or len(b[0]) not in b[2]: continue
            labels = {abs(x) for x in p[0][i:j]}
            if labels & {abs(x) for x in p[0][:i] + p[0][j:]}: continue
            sf = verify_products.faces(p[0], p[1])
            owner = {h: idx for idx, f in enumerate(sf) for h in f}
            if owner[i,0] != owner[j,0] or owner[i,1] != owner[j,1]: continue
            host = verify_local_knots.induced(p, list(range(i))+list(range(j,n)), set(range(i+1,j)), False)
            knot = verify_local_knots.induced(p, list(range(i,j)), set(range(i))|set(range(j+1,n+1)))
            if norm(host) != a or norm(knot) != b: continue
            if p in seen: continue
            seen.add(p)
            picked["internal_block"].append((p, i, j, a, b))
            if len(picked["internal_block"]) >= args.per_kind: break
        verify_products.faces.cache_clear()
    if any(not picked[k] for k in picked):
        raise SystemExit("could not find a verified positive of each split type")
    used = set()
    for cases in picked.values():
        for case in cases:
            for factor in case[3:]:
                used.update(symmetry_orbit(factor))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    factor_path = args.output_dir / "composite_factors.tsv"
    missing = used - all_factor_rows.keys()
    if missing:
        raise SystemExit(f"fresh sidecar is missing {len(missing)} required symmetry-image factor records")
    factor_path.write_text(f"#schema=knotoid-factor-invariants-v1\n#source_sha256={digest}\n#max_crossings=4\n" + HEADER + "".join(all_factor_rows[k] + "\n" for k in sorted(used)))
    case_path = args.output_dir / "composite_cases.tsv"
    with case_path.open("w") as out:
        out.write("kind\tstart\tend\tsource_code\tsource_signs\tsource_ext\tfactor_a_code\tfactor_a_signs\tfactor_a_ext\tfactor_b_code\tfactor_b_signs\tfactor_b_ext\n")
        for kind, cases in picked.items():
            for p, start, end, a, b in cases:
                vals = (kind, start, end, *fields(p), *fields(a), *fields(b))
                out.write("\t".join(map(str, vals)) + "\n")
    print(json.dumps({k: len(v) for k,v in picked.items()}, sort_keys=True))

if __name__ == "__main__": main()
