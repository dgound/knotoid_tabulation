"""Independent affine-equation reference used to build the regression fixture.

This module uses only Python's standard library and transcribed public input
records from Goundaroulis–Dorier–Stasiak, arXiv:1902.07277v2, Table 2.
It is kept separate from the Rust implementation so the fixture remains an
independent comparison.
"""
import itertools
from collections import Counter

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


def rotation_faces(word, signs):
    """Return the face cycles of the signed Gauss word rotation system."""
    n = len(signs)
    assert len(word) == 2 * n
    rotation = {}
    for crossing in range(1, n + 1):
        over, under = word.index(crossing), word.index(-crossing)
        oi, oo = (over, 1), (over + 1, 0)
        ui, uo = (under, 1), (under + 1, 0)
        rotation[crossing] = [oo, uo, oi, ui] if signs[crossing - 1] == "+" else [oo, ui, oi, uo]
    rotation["tail"] = [(0, 0)]
    rotation["head"] = [(2 * n, 1)]
    owner = {dart: vertex for vertex, darts in rotation.items() for dart in darts}

    def next_dart(dart):
        opposite = (dart[0], 1 - dart[1])
        darts = rotation[owner[opposite]]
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
        assert current == dart
        faces.append(face)
    assert len(faces) == n + 1
    return faces


def affine_solve(rows, n, q):
    rows = [[x % q for x in row] for row in rows]
    pivots = []
    for col in range(n):
        pivot = next((i for i in range(len(pivots), len(rows)) if rows[i][col]), None)
        if pivot is None:
            continue
        p = len(pivots)
        rows[p], rows[pivot] = rows[pivot], rows[p]
        scale = pow(rows[p][col], -1, q)
        rows[p] = [x * scale % q for x in rows[p]]
        for i in range(len(rows)):
            if i != p:
                scale = rows[i][col]
                rows[i] = [(x - scale * y) % q for x, y in zip(rows[i], rows[p])]
        pivots.append(col)
    if any(not any(row[:n]) and row[n] for row in rows):
        return None
    point = [0] * n
    for i, col in enumerate(pivots):
        point[col] = rows[i][n]
    basis = []
    for col in range(n):
        if col not in pivots:
            vector = [0] * n
            vector[col] = 1
            for i, pivot in enumerate(pivots):
                vector[pivot] = -rows[i][col] % q
            basis.append(vector)
    return point, basis


def solve_record(word, signs, exterior, q):
    faces = rotation_faces(word, signs)
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    arcs = len(word) + 1
    n = arcs + len(faces)
    equations = []

    def equation(terms, rhs=0):
        row = [0] * (n + 1)
        for j, coefficient in terms:
            row[j] += coefficient
        row[n] = rhs
        equations.append(row)

    for crossing, sign in enumerate(signs, 1):
        under, over = word.index(-crossing), word.index(crossing)
        if q == 3:
            equation([(under + 1, 1), (under, -1)], 1 if sign == "+" else -1)
            equation([(over + 1, 1), (under, 1), (over, 1)], 1 if sign == "+" else 2)
        else:
            equation([(under + 1, 1), (under, -4), (over, -(3 if sign == "+" else 4))])
            equation([(over + 1, 1), (over, -(2 if sign == "+" else 3))])
    for arc in range(arcs):
        equation([(arcs + face_of[(arc, 0)], 1), (arcs + face_of[(arc, 1)], 1), (arc, -1)])
    exterior_set = set(exterior)
    ext = next(i for i, face in enumerate(faces) if {arc for arc, _ in face} == exterior_set)
    projection = [arcs + ext, arcs + face_of[(0, 0)], 0,
                  arcs + face_of[(arcs - 1, 1)], arcs - 1]
    solution = affine_solve(equations, n, q)
    counts = Counter()
    if solution is None:
        return {"point": None, "basis": [], "tuples": []}
    point, basis = solution
    for coefficients in itertools.product(range(q), repeat=len(basis)):
        vector = [(point[j] + sum(t * b[j] for t, b in zip(coefficients, basis))) % q for j in range(n)]
        assert all((sum(a * x for a, x in zip(row[:n], vector)) - row[n]) % q == 0 for row in equations)
        counts[tuple(vector[j] for j in projection)] += 1
    return {
        "point": [point[j] for j in projection],
        "basis": [[vector[j] for j in projection] for vector in basis],
        "solution_dimension": len(basis),
        "tuples": [[list(key), multiplicity] for key, multiplicity in sorted(counts.items())],
    }
