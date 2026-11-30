"""Read-only screening invariants for signed heights and knotoid closures.

The calculations here are discovery and certificate-generation helpers. A
shortcut's sign sequence is not itself an isotopy invariant. Exact signed
heights are reported only when a displayed shortcut meets Linov's polynomial
lower bounds; a unique minimal sequence is reported only when both bounds are
sharp. Height-one tangle hypotheses are deliberately left explicit.
"""

from __future__ import annotations

from collections import Counter, deque
from itertools import product
from math import comb
from typing import Any, Iterable


def _rotation_faces(word: list[int], signs: list[str]):
    """Construct directed face walks from an extended Gauss word.

    This is the small, side-effect-free rotation-system construction used by
    the repository's conversion audit. Positive crossing convention is
    [over-out, under-out, over-in, under-in]; negative crossings use
    [over-out, under-in, over-in, under-out].
    """
    n = len(signs)
    if len(word) != 2 * n:
        raise ValueError("a diagram must have two visits per crossing")
    if any(sign not in ("+", "-") for sign in signs):
        raise ValueError("crossing signs must be '+' or '-'")
    if Counter(word) != Counter([*range(1, n + 1), *range(-n, 0)]):
        raise ValueError("each crossing must occur once over and once under")

    over, under = {}, {}
    for p, visit in enumerate(word):
        (over if visit > 0 else under)[abs(visit)] = p
    rotation = {}
    for crossing in range(1, n + 1):
        po, pu = over[crossing], under[crossing]
        oi, oo = (po, 1), (po + 1, 0)
        ui, uo = (pu, 1), (pu + 1, 0)
        rotation[("x", crossing)] = (
            [oo, uo, oi, ui] if signs[crossing - 1] == "+"
            else [oo, ui, oi, uo]
        )
    rotation[("tail", 0)] = [(0, 0)]
    rotation[("head", 0)] = [(2 * n, 1)]
    owner = {dart: vertex for vertex, darts in rotation.items() for dart in darts}
    if len(owner) != 2 * (2 * n + 1):
        raise ValueError("rotation system has missing or repeated darts")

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
        if current != dart:
            raise ValueError("face walk failed to close at its starting dart")
        faces.append(face)
    if len(faces) != n + 1:
        raise ValueError("rotation system fails the spherical Euler face count")
    return rotation, faces


def shortest_shortcuts(word: Iterable[int], signs: Iterable[str]):
    """Return every shortest dual path from tail to head in this drawing.

    Each path is a list of ``(arc_index, intersection_sign)`` in the order a
    shortcut travels from tail to head. This is an upper-bound witness in the
    displayed diagram, not an invariant shortcut.
    """
    word, signs = list(word), list(signs)
    _, faces = _rotation_faces(word, signs)
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    start, target = face_of[(0, 0)], face_of[(len(word), 1)]
    adjacency = {i: [] for i in range(len(faces))}
    for arc in range(len(word) + 1):
        right, left = face_of[(arc, 0)], face_of[(arc, 1)]
        if right != left:
            adjacency[right].append((left, arc, 1))
            adjacency[left].append((right, arc, -1))

    distance = {start: 0}
    queue = deque([start])
    while queue:
        face = queue.popleft()
        for other, _, _ in adjacency[face]:
            if other not in distance:
                distance[other] = distance[face] + 1
                queue.append(other)
    if target not in distance:
        raise ValueError("tail and head are disconnected in the dual graph")
    shortest = distance[target]
    paths = []

    def extend(face, path):
        if face == target:
            paths.append(path)
            return
        for other, arc, sign in adjacency[face]:
            if distance.get(other) == distance[face] + 1 and distance[other] <= shortest:
                extend(other, path + [(arc, sign)])

    extend(start, [])
    paths = [path for path in paths if len(path) == shortest]
    if not paths:
        raise ValueError("no shortest tail-to-head dual path was reconstructed")
    return paths


def _path_data(word: list[int], signs: list[str], path: list[tuple[int, int]]):
    positions = {visit: i for i, visit in enumerate(word)}
    indices = []
    for crossing in range(1, len(signs) + 1):
        i, j = sorted((positions[crossing], positions[-crossing]))
        indices.append(sum(sign for arc, sign in path if i < arc <= j))
    writhes = Counter()
    for index, sign in zip(indices, signs):
        if index:
            writhes[index] += 1 if sign == "+" else -1
    if any(value % 2 for value in writhes.values()):
        raise ValueError("index-polynomial writhe sum is unexpectedly odd")
    coefficients = {index: value // 2 for index, value in writhes.items() if value}
    constant = -sum(coefficients.values())
    if constant:
        coefficients[0] = constant
    coefficients = dict(sorted(coefficients.items()))
    degree_positive = max([0, *coefficients.keys()])
    degree_negative = max([0, *(-index for index in coefficients)])
    # This sequence is listed in the order the knotoid itself meets the
    # shortcut, hence sorted by arc index, not shortcut-travel order.
    sequence = tuple(sign for _, sign in sorted(path))
    return {
        "path_tail_to_head": [[arc, sign] for arc, sign in path],
        "shortcut_sign_sequence": list(sequence),
        "crossing_indices": indices,
        "index_polynomial": coefficients,
        "degree_positive": degree_positive,
        "degree_negative": degree_negative,
        "shortcut_plus_count": sequence.count(1),
        "shortcut_minus_count": sequence.count(-1),
    }


def analyze_signed_height(word: Iterable[int], signs: Iterable[str]):
    """Compute the index polynomial and any certified signed-height bounds.

    Linov Theorem 1.5 gives ``h+ >= deg+ F`` and ``h- >= deg- F``. The
    shortcut gives the corresponding upper bounds. Equality in a component
    is certified only when that shortcut's count equals its degree. The
    unique minimal sequence is certified only when both equalities hold
    (Linov Theorem 1.8).
    """
    word, signs = list(word), list(signs)
    paths = shortest_shortcuts(word, signs)
    path_results = [_path_data(word, signs, path) for path in paths]
    first = path_results[0]
    consistent = all(
        result["crossing_indices"] == first["crossing_indices"]
        and result["index_polynomial"] == first["index_polynomial"]
        for result in path_results[1:]
    )
    if not consistent:
        raise ValueError("shortest shortcuts disagree on crossing indices or index polynomial")
    degree_plus, degree_minus = first["degree_positive"], first["degree_negative"]
    plus_witnesses = [r for r in path_results if r["shortcut_plus_count"] == degree_plus]
    minus_witnesses = [r for r in path_results if r["shortcut_minus_count"] == degree_minus]
    simultaneous_witnesses = [
        r for r in plus_witnesses if r["shortcut_minus_count"] == degree_minus
    ]
    unique_sequences = {
        tuple(r["shortcut_sign_sequence"]) for r in simultaneous_witnesses
    }
    if len(unique_sequences) > 1:
        raise ValueError("sharp shortest shortcuts contradict the unique minimal sequence theorem")
    unique_sequence = list(next(iter(unique_sequences))) if unique_sequences else None
    simultaneous = bool(simultaneous_witnesses)
    return {
        "index_polynomial": first["index_polynomial"],
        "degree_positive": degree_plus,
        "degree_negative": degree_minus,
        "shortest_path_length": len(paths[0]),
        "shortest_path_count": len(paths),
        "shortest_path_index_consistency": consistent,
        "paths": path_results,
        "certified_h_plus": degree_plus if plus_witnesses else None,
        "certified_h_minus": degree_minus if minus_witnesses else None,
        "plus_certifying_path_count": len(plus_witnesses),
        "minus_certifying_path_count": len(minus_witnesses),
        "simultaneous_certifying_path_count": len(simultaneous_witnesses),
        "unique_minimal_sequence": unique_sequence,
        "unique_sequence_certified": simultaneous,
        "status": "unique_minimal_sequence_certified" if simultaneous else "partial_or_unknown",
    }


def analyze(word: Iterable[int], signs: Iterable[str]):
    """Stable compact API for the unresolved-pair harness."""
    result = analyze_signed_height(word, signs)
    heights = None
    if result["certified_h_plus"] is not None and result["certified_h_minus"] is not None:
        heights = [result["certified_h_plus"], result["certified_h_minus"]]
    return {
        "index_polynomial": result["index_polynomial"],
        "degree_positive": result["degree_positive"],
        "degree_negative": result["degree_negative"],
        "unique_minimal_sequence": result["unique_minimal_sequence"],
        "certified_signed_heights": heights,
        "details": result,
    }


def compare_oriented(first: dict[str, Any], second: dict[str, Any]):
    """Compare two analysis results for oriented spherical equivalence."""
    if first["index_polynomial"] != second["index_polynomial"]:
        return {"equivalent": False, "reason": "index_polynomial_mismatch"}
    if first["unique_sequence_certified"] and second["unique_sequence_certified"]:
        if first["unique_minimal_sequence"] != second["unique_minimal_sequence"]:
            return {"equivalent": False, "reason": "unique_minimal_sequence_mismatch"}
        return {"equivalent": None, "reason": "invariants_agree"}
    return {"equivalent": None, "reason": "insufficient_certification"}


INVOLUTIONS = (
    "id", "mir", "sym", "mir_sym", "rev", "mir_rev", "sym_rev", "mir_sym_rev"
)


def transform_diagram(word: Iterable[int], signs: Iterable[str], operation: str):
    """Apply the repository's eight explicit signed-Gauss-code transforms."""
    word, signs = list(word), list(signs)
    if operation not in INVOLUTIONS:
        raise ValueError(f"unknown transform: {operation}")
    reversed_word = operation.endswith("rev")
    switch_visits = operation in ("mir", "mir_sym", "mir_rev", "mir_sym_rev")
    switch_signs = operation in ("mir", "sym", "mir_rev", "sym_rev")
    if reversed_word:
        word.reverse()
    if switch_visits:
        word = [-visit for visit in word]
    if switch_signs:
        signs = ["-" if sign == "+" else "+" for sign in signs]
    return word, signs


def analyze_all_involutions(word: Iterable[int], signs: Iterable[str]):
    """Recompute, rather than infer by transformation laws, all eight cases."""
    word, signs = list(word), list(signs)
    return {
        operation: analyze_signed_height(*transform_diagram(word, signs, operation))
        for operation in INVOLUTIONS
    }


def height_one_screen(analysis: dict[str, Any]):
    """Report whether signed-height data are compatible with Linov's height-1 theorem.

    This does not certify primeness, a valid source tangle, absence of local
    knots, or nontriviality. Those remain explicit diagrammatic/topological
    proof obligations.
    """
    detail = analysis.get("details", analysis)
    h_plus, h_minus = detail["certified_h_plus"], detail["certified_h_minus"]
    candidate = (h_plus, h_minus) in ((1, 0), (0, 1))
    return {
        "height_one_candidate": candidate,
        "certified_height_pair": [h_plus, h_minus] if h_plus is not None and h_minus is not None else None,
        "theorem": "Linov, Signed Heights of Knotoids, Theorem 6.1 (direct spherical correspondence)",
        "required_checks": [
            "the knotoid is prime and has the certified signed-height pair (1,0) or (0,1)",
            "the cut tangle has the prescribed four boundary points and strand pairing",
            "no ball in the tangle contains a nontrivial proper 1-tangle (no local knots)",
            "the tangle is not the trivial two-straight-strand tangle",
            "the endpoint/cap action transferring a tangle symmetry to reversal is an explicit spherical isotopy",
        ],
        "automatically_certified_from_gauss_code": [],
        "status": "candidate_requires_topological_checks" if candidate else "not_certified_height_one",
    }


def _theta_words(word: list[int], signs: list[str], path: list[tuple[int, int]]):
    """Build the two parallel shortcut edges used for over/under closures."""
    _, faces = _rotation_faces(word, signs)
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    current = face_of[(0, 0)]
    n = len(signs)
    inserts, plus, minus = {}, [], []
    out_signs = list(signs)
    for j, (arc, _) in enumerate(path):
        if arc in inserts:
            raise ValueError("shortcut path crosses the same arc more than once")
        a, b = n + 2 * j + 1, n + 2 * j + 2
        if current == face_of[(arc, 0)]:
            delta, current = 1, face_of[(arc, 1)]
        elif current == face_of[(arc, 1)]:
            delta, current = -1, face_of[(arc, 0)]
        else:
            raise ValueError("shortcut path is inconsistent with its face sequence")
        out_signs.extend(["-" if delta == 1 else "+", "+" if delta == 1 else "-"])
        inserts[arc] = [-a, b] if delta == 1 else [b, -a]
        plus.append(a)
        minus.append(-b)
    if current != face_of[(len(word), 1)]:
        raise ValueError("shortcut does not terminate at the head face")
    old = []
    for arc in range(len(word) + 1):
        old.extend(inserts.get(arc, []))
        if arc < len(word):
            old.append(word[arc])
    return {"zero": old, "plus": plus, "minus": minus}, out_signs


def _constituent(words: dict[str, list[int]], signs: list[str], edge_a: str, edge_b: str):
    old = words[edge_a] + words[edge_b][::-1]
    present = Counter(abs(visit) for visit in old)
    keep = {crossing for crossing, count in present.items() if count == 2}
    old = [visit for visit in old if abs(visit) in keep]
    labels = {crossing: i + 1 for i, crossing in enumerate(sorted(keep))}
    word = [labels[abs(visit)] * (1 if visit > 0 else -1) for visit in old]
    closure_signs = []
    for crossing in sorted(keep):
        in_a = any(abs(visit) == crossing for visit in words[edge_a])
        in_b = any(abs(visit) == crossing for visit in words[edge_b])
        sign = 1 if signs[crossing - 1] == "+" else -1
        closure_signs.append(sign * (-1 if in_a and in_b else 1))
    return word, closure_signs


def normalized_bracket(word: Iterable[int], signs: Iterable[int]):
    """Exact normalized bracket of a knot diagram; exponents map to coefficients."""
    word, signs = list(word), list(signs)
    n = len(signs)
    if n == 0:
        if word:
            raise ValueError("zero-crossing knot word must be empty")
        return {0: 1}
    if len(word) != 2 * n or Counter(word) != Counter([*range(1, n + 1), *range(-n, 0)]):
        raise ValueError("knot word must contain each signed crossing once")
    if any(sign not in (-1, 1) for sign in signs):
        raise ValueError("bracket signs must be +/-1")
    rotations = []
    for crossing, sign in enumerate(signs, 1):
        over = word.index(crossing)
        under = word.index(-crossing)
        oi, oo = over, (over + 1) % (2 * n)
        ui, uo = under, (under + 1) % (2 * n)
        rotations.append((oo, uo, oi, ui) if sign == 1 else (oo, ui, oi, uo))
    result = {}
    for bits in product((0, 1), repeat=n):
        parent = list(range(2 * n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for rotation, bit in zip(rotations, bits):
            pairs = (((0, 1), (2, 3)) if bit == 0 else ((0, 3), (1, 2)))
            for i, j in pairs:
                parent[find(rotation[i])] = find(rotation[j])
        circles_minus_one = len({find(x) for x in range(2 * n)}) - 1
        base = n - 2 * sum(bits) + 3 * sum(signs)
        coefficient = (-1) ** (circles_minus_one + sum(signs))
        for j in range(circles_minus_one + 1):
            power = base + 2 * circles_minus_one - 4 * j
            result[power] = result.get(power, 0) + coefficient * comb(circles_minus_one, j)
    return dict(sorted((power, int(value)) for power, value in result.items() if value))


def ordered_closure_polynomials(word: Iterable[int], signs: Iterable[str]):
    """Compute the ordered over- and under-closure normalized brackets.

    A deterministic first shortest shortcut supplies the parallel closing
    edges. The ordered pair is the global spherical closure invariant. These
    polynomials do not certify the constituent closures of an arbitrary cut
    tangle; that is a separate construction requiring an explicit cut proof.
    """
    word, signs = list(word), list(signs)
    paths = shortest_shortcuts(word, signs)
    words, theta_signs = _theta_words(word, signs, paths[0])
    over_word, over_signs = _constituent(words, theta_signs, "zero", "plus")
    under_word, under_signs = _constituent(words, theta_signs, "zero", "minus")
    return {
        "shortcut_path": [[arc, sign] for arc, sign in paths[0]],
        "over": normalized_bracket(over_word, over_signs),
        "under": normalized_bracket(under_word, under_signs),
    }


def ordered_closures(word: Iterable[int], signs: Iterable[str]):
    """Return ``[over_closure, under_closure]`` for the root's harness API."""
    pair = ordered_closure_polynomials(word, signs)
    return [pair["over"], pair["under"]]


def transform_closure_pair(pair: dict[str, dict[int, int]], operation: str):
    """Apply the explicit over/under-closure action of a diagram operation."""
    if operation not in INVOLUTIONS:
        raise ValueError(f"unknown transform: {operation}")
    over, under = pair["over"], pair["under"]

    def bar(polynomial):
        return {-power: coefficient for power, coefficient in polynomial.items()}

    if operation in ("id", "rev"):
        return {"over": dict(over), "under": dict(under)}
    if operation in ("mir", "mir_rev"):
        return {"over": bar(under), "under": bar(over)}
    if operation in ("sym", "sym_rev"):
        return {"over": bar(over), "under": bar(under)}
    return {"over": dict(under), "under": dict(over)}
