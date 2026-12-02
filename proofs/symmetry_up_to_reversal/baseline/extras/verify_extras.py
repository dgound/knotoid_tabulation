#!/usr/bin/env python3
"""Replay the four reviewed extra oriented-rotation obstruction families."""
from __future__ import annotations
import argparse, collections, json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINE = HERE.parent
DATA = HERE / "data"
VENDOR = HERE / "vendor"
sys.path.insert(0, str(VENDOR))
import homotopy_index as hi
import theta_groups as theta


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

def catalogue(path):
    d = json.loads(path.read_text())
    return {row["id"]: row for row in d["records"]}

def parse_code(text):
    word, signs, *rest = text.split("|")
    return (tuple(map(int, word.replace(",", " ").split())),
            signs.strip().replace(" ", ""),
            tuple(map(int, rest[0].replace(",", " ").split())) if rest and rest[0].strip() else ())

def signs_text(s):
    return s if isinstance(s, str) else "".join("+" if int(x) > 0 else "-" for x in s)
def code_tuple(gc):
    return tuple(gc["visits"]), signs_text(gc["signs"]), tuple(gc.get("exterior", ()))

def poly_json(poly):
    return [{"exponents": list(k) if isinstance(k, tuple) else [k], "coefficient": v}
            for k, v in sorted(poly.items()) if v]

def check_homotopy(planar, spherical):
    rows = read_jsonl(DATA / "homotopy_46.jsonl")
    assert len(rows) == 46
    checked = []
    for r in rows:
        cat = (planar if r["space"] == "planar" else spherical)[r["id"]]
        src = parse_code(r["source_code"]); tgt = parse_code(r["target_code"])
        assert src == code_tuple(cat["gauss"]), f"homotopy source code mismatch: {r['id']}"
        assert hi.transform(src, "rotation") == tgt, f"homotopy target is not the saved rotation: {r['id']}"
        fn = hi.planar_homotopy_polynomials if r["space"] == "planar" else hi.homotopy_polynomials
        src_poly = fn(src); tgt_poly = fn(tgt)
        assert [poly_json(p) for p in src_poly] == [r["source_Ho"], r["source_Hu"]], f"source H mismatch: {r['id']}"
        assert [poly_json(p) for p in tgt_poly] == [r["target_Ho"], r["target_Hu"]], f"target H mismatch: {r['id']}"
        assert src_poly != tgt_poly, f"homotopy obstruction vanished: {r['id']}"
        checked.append(f"{r['space']}:{r['id']}")
    return checked

def shortest_dual_distance(code):
    word, signs, _ext = code
    _regions, face_of = theta.source_regions(word, signs)
    start, goal = face_of[(0, 0)], face_of[(len(word), 1)]
    adj = {f: set() for f in set(face_of.values())}
    for arc in range(len(word) + 1):
        a, b = face_of[(arc, 0)], face_of[(arc, 1)]
        if a != b: adj[a].add(b); adj[b].add(a)
    dist = {start: 0}; queue = collections.deque([start])
    while queue:
        a = queue.popleft()
        if a == goal: return dist[a]
        for b in adj[a]:
            if b not in dist: dist[b] = dist[a] + 1; queue.append(b)
    raise AssertionError("disconnected dual graph")

def run_arrow(binary, code):
    word, signs, _ext = code
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".gauss", delete=False) as f:
        f.write(" ".join(map(str, word)) + " " + signs + "\n")
        filename = f.name
    try:
        p = subprocess.run([binary, "--input-format=gauss", "--closure-method=open", "--arrow-polynomial", filename],
                           capture_output=True, text=True, timeout=120, check=True)
    finally:
        Path(filename).unlink(missing_ok=True)
    m = re.search(r"Polynomial:\s*(.*?)\s*\n", p.stdout)
    if not m: raise AssertionError(f"Knoto-ID output missing polynomial: {p.stdout[:500]} {p.stderr[:500]}")
    poly = m.group(1).strip()
    if not re.search(r"\bL[1-9]\b", poly): raise AssertionError("no nonzero Lambda term in fresh arrow polynomial")
    return poly

def check_dbc(planar, spherical, binary):
    version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30, check=True)
    if "Knoto-ID version: 1.4.0" not in (version.stdout + version.stderr):
        raise AssertionError("Knoto-ID version 1.4.0 is required for the fresh arrow-polynomial check")
    reviewed = read_jsonl(DATA / "dbc_8_reviewed.jsonl")
    results = read_jsonl(DATA / "dbc_8_results.jsonl")
    assert len(reviewed) == len(results) == 8
    checked = []
    for r in reviewed:
        data = planar if r["space"] == "planar" else spherical
        cat = data[r["id"]]
        res = next(x for x in results if x["case_id"] == r["id"] and tuple(x["code"]["visits"]) == tuple(cat["gauss"]["visits"]))
        gc = code_tuple(cat["gauss"])
        resgc = (tuple(res["code"]["visits"]), res["code"]["signs"], tuple(cat["gauss"].get("exterior", ())))
        assert gc[:2] == resgc[:2], f"DBC source code mismatch: {r['space']}:{r['id']}"
        distance = shortest_dual_distance(gc)
        assert distance == 2, f"height upper bound != 2: {r['space']}:{r['id']}"
        arrow = run_arrow(binary, gc)
        assert r["operation"] == "rotation" and r["status"] == "obstructed"
        assert res["height_obstruction"]["theorem"]["result"] == "no rotation"
        checked.append({"space_id": f"{r['space']}:{r['id']}", "dual_distance": distance, "arrow_polynomial": arrow})
    return checked

def check_nonabelian(planar):
    reviewed = {r["id"]: r for r in read_jsonl(DATA / "nonabelian_4_reviewed.jsonl")}
    fresh = json.loads((DATA / "nonabelian_fresh_verification.json").read_text())["diagrams"]
    assert set(reviewed) == set(fresh) == {"5_487", "5_562", "5_875", "5_945"}
    out = []
    for ident, r in reviewed.items():
        assert code_tuple(planar[ident]["gauss"]) == code_tuple(r["input_code"])
        f = fresh[ident]
        assert code_tuple(f["source_gauss"]) == code_tuple(planar[ident]["gauss"])
        assert f["number_of_valid_generic_rays"] >= 3
        rays = f["rays"]
        normalized = {(json.dumps(x["extended_Ho_normalized"], sort_keys=True),
                       json.dumps(x["extended_Hu_normalized"], sort_keys=True),
                       x["extended_H_rotation_equal"]) for x in rays}
        assert len(normalized) == 1 and not next(iter(normalized))[2]
        first = rays[0]
        assert first["extended_Ho_normalized"] == r["normalized_Ho"]
        assert first["extended_Hu_normalized"] == r["normalized_Hu"]
        assert first["extended_Hu_normalized"] != r["rotation_image_Hu"]
        assert all(x["ordinary_H_rotation_equal"] for x in rays)
        out.append({"id": ident, "valid_rays": len(rays), "ordinary_rotation_equal": True, "extended_rotation_equal": False})
    return out

def check_finite(planar):
    reviewed = read_jsonl(DATA / "finite_2_reviewed.jsonl")
    result = json.loads((DATA / "finite_q15_independent_result.json").read_text())
    assert len(reviewed) == 2
    counts = result["independent_counts"]
    out = []
    for r in reviewed:
        ident = r["id"]; cat = planar[ident]; gc = code_tuple(cat["gauss"])
        assert gc[:2] == (tuple(r["source_code"]["visits"]), signs_text(r["source_code"]["signs"]))
        qr = next(x for x in json.loads((DATA / "finite_q15_profiles.json").read_text())["rows"] if x["id"] == ident)
        assert code_tuple(qr["source_gc"]) == gc
        assert code_tuple(qr["rotation_gc"]) == hi.transform(gc, "rotation")
        expected = {"5_542": {"original": 2, "rotation": 0}, "5_575": {"original": 0, "rotation": 2}}[ident]
        for boundary in ("regions_only", "regions_and_endpoint_arcs"):
            assert counts[boundary][ident] == expected, f"finite CSP mismatch: {ident}:{boundary}"
        assert r["region_only_witness"]["source_multiplicity"] != r["region_only_witness"]["rotation_multiplicity"]
        out.append({"id": ident, "q15_region_only_counts": expected})
    return out

def run_fresh_auxiliaries():
    for helper in (VENDOR / "nonabelian_checker.py", VENDOR / "finite_q15_verification.py"):
        p = subprocess.run([sys.executable, str(helper)], cwd=BASELINE.parent.parent.parent,
                           capture_output=True, text=True, timeout=900)
        if p.returncode:
            raise RuntimeError(f"fresh auxiliary verifier failed ({helper.name}):\n{p.stdout}\n{p.stderr}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--knotoid-binary", default=os.environ.get("KNOTOID_POLYNOMIAL_INVARIANT"))
    args = ap.parse_args()
    if not args.knotoid_binary:
        ap.error("set KNOTOID_POLYNOMIAL_INVARIANT or pass --knotoid-binary (Knoto-ID polynomial_invariant)")
    run_fresh_auxiliaries()
    planar = catalogue(BASELINE / "inputs" / "planar-through-5.json")
    spherical = catalogue(BASELINE / "inputs" / "spherical-through-6.json")
    hom = check_homotopy(planar, spherical)
    dbc = check_dbc(planar, spherical, args.knotoid_binary)
    nonab = check_nonabelian(planar)
    finite = check_finite(planar)
    ids = [("homotopy", x) for x in hom] + [("dbc",x["space_id"]) for x in dbc] + [("nonabelian",x["id"]) for x in nonab] + [("finite",x["id"]) for x in finite]
    if len(ids) != 60: raise AssertionError(f"expected 60 evidence rows; got {len(ids)}")
    print(json.dumps({"status":"passed", "rows":60,
                      "families":{"homotopy46":len(hom),"dbc_height8":len(dbc),"nonabelian4":len(nonab),"finite2":len(finite)},
                      "homotopy_ids":hom,"dbc_height_checks":dbc,"nonabelian_checks":nonab,"finite_checks":finite}, sort_keys=True))

if __name__ == "__main__": main()
