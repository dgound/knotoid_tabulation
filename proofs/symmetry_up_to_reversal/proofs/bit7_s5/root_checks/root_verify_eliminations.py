"""Replay saved elementary group eliminations without importing the reducer."""
from pathlib import Path
from collections import Counter
import hashlib
import json

BASE = Path(__file__).resolve().parent.parent

def inverse(w):
    return [-x for x in w[::-1]]

def reduce_word(w):
    out = []
    for x in w:
        if out and out[-1] == -x:
            out.pop()
        else:
            out.append(x)
    return out

def cyclic(w):
    out = reduce_word(w)
    while len(out) > 1 and out[0] == -out[-1]:
        out = out[1:-1]
    return out

def replace(w, g, image):
    expanded = []
    for x in w:
        expanded.extend(image if x == g else inverse(image) if x == -g else [x])
    return reduce_word(expanded)

def read_input(path):
    data = {"OR": [], "RR": [], "IM": {}, "PTAIL": {}, "PHEAD": {}}
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if f[0] in ("ORIG_IDS", "FREE_IDS"):
            data[f[0]] = [int(x) for x in f[1].split()]
        elif f[0] in ("OR", "RR"):
            w = [] if f[2] == "-" else [int(x) for x in f[2].split()]
            assert len(w) == int(f[1])
            data[f[0]].append(w)
        elif f[0] in ("IM", "PTAIL", "PHEAD"):
            w = [] if f[3] == "-" else [int(x) for x in f[3].split()]
            assert len(w) == int(f[2])
            data[f[0]][int(f[1])] = w
    return data

def audit(label, path, trace):
    d = read_input(path)
    original_ids, final_ids = d["ORIG_IDS"], d["FREE_IDS"]
    def decode(w, ids):
        return [(1 if x > 0 else -1) * ids[abs(x)-1] for x in w]
    rels = [cyclic(decode(w, original_ids)) for w in d["OR"]]
    rels = [w for w in rels if w]
    images = {g: [g] for g in original_ids}
    active = set(original_ids)
    for step in trace:
        g, r, image = step["eliminated"], step["from_relator"], step["solved_word"]
        assert g in active and r in rels, (label, g, "missing defining relator")
        assert sum(abs(x) == g for x in r) == 1, (label, g, "not a unique occurrence")
        i = next(i for i,x in enumerate(r) if abs(x) == g)
        rest = reduce_word(r[i+1:] + r[:i])
        expected = inverse(rest) if r[i] > 0 else rest
        assert image == expected and all(abs(x) != g for x in image)
        rels.remove(r)
        rels = [cyclic(replace(w, g, image)) for w in rels]
        rels = [w for w in rels if w]
        images = {k: replace(w, g, image) for k,w in images.items()}
        active.remove(g)
    assert active == set(final_ids), (label, "remaining generators")
    assert Counter(map(tuple, rels)) == Counter(tuple(decode(w, final_ids)) for w in d["RR"]), (label, "reduced relators")
    for i,g in enumerate(original_ids):
        assert images[g] == decode(d["IM"][i], final_ids), (label, g, "reconstruction")
    # The last three original relators are tail, head, infinity. Any two
    # meridians at either trivalent vertex generate its whole local subgroup.
    for key, rel in (("PTAIL", d["OR"][-3]), ("PHEAD", d["OR"][-2])):
        assert len(rel) == 3
        for i,x in enumerate(rel):
            actual = decode(d[key][i], final_ids)
            expected = images[original_ids[abs(x)-1]]
            assert actual in (expected, inverse(expected)), (label, key, i)
    return {"id": label, "eliminations": len(trace), "remaining_generators": len(final_ids),
            "input_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "verified": True}

def main():
    pre = json.loads((BASE/"s5/preflight.json").read_text())
    alt = json.loads((BASE/"root_checks/target_alt_tietze_manifest.json").read_text())
    results = [audit(r["id"], r["input_file"], r["Tietze_eliminations"]) for r in pre["records"]]
    results += [audit("TARGET_ALT_"+r["id"], r["input_path"], r["trace"]) for r in alt["records"]]
    report = {"method": "Independent literal replay of every once-occurring generator elimination, all remaining relators, original generator reconstruction words, and local meridian images.",
              "verified_presentations": len(results), "all_verified": True, "results": results}
    (BASE/"root_checks/root_elimination_verification.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({"verified_presentations": len(results), "all_verified": True}))

if __name__ == "__main__":
    main()
