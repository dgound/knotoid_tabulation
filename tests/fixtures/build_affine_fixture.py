#!/usr/bin/env python3
"""Regenerate the 192 exact Python reference evaluations (no Rust imports).

Uses the independent equation solver and published source records in this
repository. Default output is the adjacent affine.tsv; no other files written.
"""
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reference.affine_reference import PUBLISHED, solve_record


def emit(path):
    with Path(path).open("w") as out:
        for _, code, signs, exterior in PUBLISHED:
            word = list(map(int, code.split()))
            arcs = list(map(int, exterior.split()))
            for rev, mir, sym in itertools.product((False, True), repeat=3):
                w = word[::-1] if rev else word[:]
                e = [len(word) - a for a in arcs] if rev else arcs[:]
                s = signs
                if mir:
                    w = [-x for x in w]
                if mir != sym:
                    s = "".join("+" if x == "-" else "-" for x in s)
                for q in (3, 5):
                    r = solve_record(w, s, e, q)
                    fields = [str(q), " ".join(map(str, w)), s, " ".join(map(str, e))]
                    fields += [json.dumps(r[k], separators=(",", ":")) for k in ("point", "basis", "tuples")]
                    out.write("\t".join(fields) + "\n")


if __name__ == "__main__":
    emit(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("affine.tsv"))
