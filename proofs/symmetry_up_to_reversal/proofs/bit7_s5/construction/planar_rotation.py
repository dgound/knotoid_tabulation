"""Minimal signed-Gauss rotation system copied from conversion_audit.py."""
from collections import Counter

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


