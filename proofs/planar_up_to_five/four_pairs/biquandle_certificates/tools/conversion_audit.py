#!/usr/bin/env python3
"""Independent signed-Gauss-code -> rotation-system audit.

The core deliberately has no dependency on the project's diagram, quandle,
or move code.  A positive crossing is oriented by
det(over tangent, under tangent) > 0.  With the traversal convention used by
the GDS extended Gauss codes this gives the cyclic dart order

    [over-out, under-out, over-in, under-in]                 (+)
    [over-out, under-in,  over-in,  under-out]               (-).

The input exterior arc sets are the published GDS Table 2 data (also copied
in unresolved_pairs.txt).  The audit checks Euler's F=n+1, endpoint darts,
and unique matching of every exterior set.
"""
from pathlib import Path
import argparse
from collections import Counter
import sys

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
# Transcribed from Goundaroulis--Dorier--Stasiak, arXiv:1902.07277,
# p.18 Table 2 (source URL below).  These are deliberately embedded so the
# audit does not silently certify a modified local input file.
GDS_SOURCE = "https://arxiv.org/pdf/1902.07277v2 (p.18 Table 2; p.6 §4.1, p.7 Fig.8)"
PUBLISHED = (
    ("5_7", "-1 -2 3 4 -3 2 -5 1 5 -4", "---++", "0 7 8"),
    ("5_421", "-1 -2 3 4 -3 2 -5 1 5 -4", "---++", "3 4 10"),
    ("5_9", "-1 2 -3 1 -4 5 -2 3 4 -5", "---++", "0 3 4 8"),
    ("5_561", "-1 2 -3 1 -4 5 -2 3 4 -5", "---++", "2 5 6 8 10"),
    ("5_12", "-1 2 -3 1 4 -5 -2 3 -4 5", "-----", "0 3 4 8"),
    ("5_593", "-1 2 -3 1 4 -5 -2 3 -4 5", "-----", "2 5 6 8 10"),
    ("5_19", "-1 2 -3 4 -5 1 -2 3 5 -4", "---++", "3 4 8 10"),
    ("5_796", "-1 2 -3 4 -5 1 -2 3 5 -4", "---++", "0 2 5 6 8"),
    ("5_21", "-1 2 -3 4 -5 1 5 -2 -4 3", "-+--+", "0 5 6"),
    ("5_814", "-1 2 -3 4 -5 1 5 -2 -4 3", "-+--+", "2 3 8 10"),
    ("5_24", "-1 2 -3 4 5 -4 -2 1 3 -5", "----+", "4 5 10"),
    ("5_891", "-1 2 -3 4 5 -4 -2 1 3 -5", "----+", "0 2 7 8"),
)
DATA = ROOT / "unresolved_pairs.txt"


def rotation_faces(seq, signs):
    n = len(signs)
    assert len(seq) == 2 * n, "a diagram must have two visits per crossing"
    assert all(sign in ("+", "-") for sign in signs), "invalid crossing sign"
    assert Counter(seq) == Counter(list(range(1, n + 1)) + list(range(-n, 0))), \
        "each crossing must appear once over and once under"
    over, under = {}, {}
    for p, value in enumerate(seq):
        (over if value > 0 else under)[abs(value)] = p
    rotation = {}
    for crossing in range(1, n + 1):
        po, pu = over[crossing], under[crossing]
        # arc p enters the crossing at endpoint 1; arc p+1 leaves at 0.
        oi, oo = (po, 1), (po + 1, 0)
        ui, uo = (pu, 1), (pu + 1, 0)
        if signs[crossing - 1] == "+":
            cyclic = [oo, uo, oi, ui]
        else:
            cyclic = [oo, ui, oi, uo]
        rotation[("x", crossing)] = cyclic
    rotation[("tail", 0)] = [(0, 0)]
    rotation[("head", 0)] = [(2 * n, 1)]

    owner = {dart: vertex for vertex, darts in rotation.items() for dart in darts}
    assert len(owner) == 2 * (2 * n + 1), "missing or repeated dart"

    def next_dart(dart):
        opposite = (dart[0], 1 - dart[1])
        vertex = owner[opposite]
        darts = rotation[vertex]
        return darts[(darts.index(opposite) + 1) % len(darts)]

    faces, seen = [], set()
    for dart in owner:
        if dart in seen:
            continue
        face, current = [], dart
        while current not in seen:
            seen.add(current)
            face.append(current)
            current = next_dart(current)
        assert current == dart, "face walk did not close at its starting dart"
        faces.append(face)
    return rotation, faces


def audit_record(seq, signs, exterior):
    rotation, faces = rotation_faces(seq, signs)
    n = len(signs)
    expected_vertices = n + 2
    expected_edges = 2 * n + 1
    assert len(rotation) == expected_vertices
    assert sum(len(face) for face in faces) == 2 * expected_edges
    assert len(faces) == n + 1, (seq, len(faces), n + 1)
    assert (0, 0) in rotation[("tail", 0)]
    assert (2 * n, 1) in rotation[("head", 0)]
    boundary_sets = [frozenset(dart[0] for dart in face) for face in faces]
    # Each endpoint has one arc with two sides.  Its two endpoint darts must
    # lie on the same face, which is the endpoint tip region.  Tail and head
    # tip regions need not be the same region.
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    assert face_of[(0, 0)] == face_of[(0, 1)]
    assert face_of[(2 * n, 0)] == face_of[(2 * n, 1)]
    matches = [i for i, boundary in enumerate(boundary_sets)
               if boundary == frozenset(exterior)]
    assert len(matches) == 1, (seq, exterior, matches)
    return len(faces), boundary_sets, matches[0]


def parse_line(line):
    code, signs, exterior, *_ = line.rstrip("\n").split("\t")
    return ([int(x) for x in code.split()], list(signs),
            [int(x) for x in exterior.split()])


def canonical_cycle(walk):
    """Ignore the starting corner, but preserve boundary direction."""
    walk = tuple(walk)
    return min(walk[i:] + walk[:i] for i in range(len(walk)))


def check_legacy(seq, signs, exterior):
    """Compare only after the independent construction, never use it as input."""
    _, faces = rotation_faces(seq, signs)
    independent = [canonical_cycle([(a, 1 if end == 0 else -1)
                                     for a, end in face]) for face in faces]
    # Optional dependency: the existing pipeline imports NumPy. The standalone
    # source/geometry audit above uses only the Python standard library.
    from quandle_invariant import region_structure
    gc = [seq, [1 if sign == "+" else -1 for sign in signs], exterior]
    regions, ext, tail, head, adjacency = region_structure(gc)
    legacy = [canonical_cycle(region) for region in regions]
    assert Counter(independent) == Counter(legacy), "directed face walks differ"
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    independent_ext = next(i for i, face in enumerate(faces)
                           if {a for a, _ in face} == set(exterior))
    assert legacy[ext] == independent[independent_ext], "exterior face differs"
    assert legacy[tail] == independent[face_of[(0, 0)]], "tail region differs"
    assert legacy[head] == independent[face_of[(2 * len(signs), 1)]], \
        "head region differs"
    expected = Counter()
    for arc in range(2 * len(signs) + 1):
        a, b = face_of[(arc, 0)], face_of[(arc, 1)]
        expected[(independent[a], independent[b], arc, 1)] += 1
        expected[(independent[b], independent[a], arc, -1)] += 1
    actual = Counter((legacy[i], legacy[j], arc, direction)
                     for i, edges in adjacency.items()
                     for j, arc, direction in edges)
    assert actual == expected, "directed region adjacency differs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--check-legacy", action="store_true",
                        help="also compare directed faces and adjacency with the pipeline")
    args = parser.parse_args()
    # zero-crossing interval and both crossing signs are endpoint/face controls
    assert audit_record([], [], [0])[0] == 1
    for seq in ([-1, 1], [1, -1]):  # under-first and over-first kinks
        for sign in ("+", "-"):
            assert audit_record(seq, [sign], [0, 1, 2])[0] == 2
    # Orders read geometrically from GDS Figure 8, not from legacy output.
    fig8, _ = rotation_faces([1, -2, -1, 2], ["+", "+"])
    assert fig8[("x", 1)] == [(1, 0), (3, 0), (0, 1), (2, 1)]
    assert fig8[("x", 2)] == [(4, 0), (2, 0), (3, 1), (1, 1)]
    assert audit_record([1, -2, -1, 2], ["+", "+"], [1, 3])[0] == 3
    if args.check_legacy:
        check_legacy([1, -2, -1, 2], ["+", "+"], [1, 3])
        for seq in ([-1, 1], [1, -1]):
            for sign in ("+", "-"):
                check_legacy(seq, [sign], [0, 1, 2])
    local_rows = [parse_line(line) for line in args.data.read_text().splitlines()
                  if line.strip()]
    published_rows = [(label, code, signs, ext) for label, code, signs, ext in PUBLISHED]
    assert len(local_rows) == len(published_rows) == 12
    for index, ((label, code, sign_text, ext_text), (seq, signs, exterior)) in enumerate(zip(published_rows, local_rows)):
        assert " ".join(map(str, seq)) == code
        assert "".join(signs) == sign_text
        assert " ".join(map(str, exterior)) == ext_text
        faces, _, match = audit_record(seq, signs, exterior)
        if args.check_legacy:
            check_legacy(seq, signs, exterior)
        print("%-6s line %2d: n=%d F=%d exterior-face=%d OK" %
              (label, index + 1, len(signs), faces, match))
    print("conversion audit: published GDS rows match local data; 12/12 pass")
    if args.check_legacy:
        print("legacy comparison: directed faces, adjacency, and distinguished regions agree")


if __name__ == "__main__":
    main()
