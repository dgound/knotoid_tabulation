"""Small algebraic H_o/H_u checker using the archived theta face geometry."""
from __future__ import annotations

from collections import deque
from pathlib import Path
import importlib.util
import sys

THETA_PATH = Path("/Users/dimos/Documents/GitHub/knotoid_classification_code/tools/unresolved_obstructions/theta_groups.py")
_spec = importlib.util.spec_from_file_location("theta_groups_for_homotopy_index", THETA_PATH)
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"cannot load {THETA_PATH}")
_theta = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _theta
_spec.loader.exec_module(_theta)


def parse_code(text: str):
    word_text, sign_text, *rest = text.split("|")
    word = tuple(int(x) for x in word_text.replace(",", " ").split())
    signs = sign_text.strip().replace(" ", "")
    ext = tuple(int(x) for x in rest[0].replace(",", " ").split()) if rest else ()
    return word, signs, ext


def encode_poly(poly: dict[int, int]):
    return {k: v for k, v in sorted(poly.items()) if v}


def inverse(poly):
    def invert(k):
        return tuple(-x for x in k) if isinstance(k, tuple) else -k
    return encode_poly({invert(k): v for k, v in poly.items()})


def negate(poly):
    return encode_poly({k: -v for k, v in poly.items()})


def _dual_tail_head_path(word, signs):
    _, face_of = _theta.source_regions(word, signs)
    start, target = face_of[(0, 0)], face_of[(len(word), 1)]
    if start == target:
        return (), face_of
    adj = {f: [] for f in set(face_of.values())}
    for arc in range(len(word) + 1):
        right, left = face_of[(arc, 0)], face_of[(arc, 1)]
        if right != left:
            adj[right].append((left, arc, 1))  # right -> left
            adj[left].append((right, arc, -1))
    for edges in adj.values():
        edges.sort()
    q = deque([start])
    parent = {start: None}
    while q and target not in parent:
        here = q.popleft()
        for there, arc, direction in adj[here]:
            if there not in parent:
                parent[there] = (here, arc, direction)
                q.append(there)
    if target not in parent:
        raise ValueError("tail and head endpoint faces are disconnected")
    path = []
    here = target
    while here != start:
        prev, arc, direction = parent[here]
        path.append((arc, direction))
        here = prev
    return tuple(reversed(path)), face_of


def homotopy_polynomials(code):
    """Return spherical H_o and H_u, keyed by x exponent around the tail."""
    word, signs, _ext = code
    _, face_of = _theta.source_regions(word, signs)
    tail_face, head_face = face_of[(0, 0)], face_of[(len(word), 1)]
    faces = set(face_of.values())
    positions = {v: i for i, v in enumerate(word)}
    ho, hu = {}, {}
    for crossing, sign_char in enumerate(signs, 1):
        i, j = sorted((positions[crossing], positions[-crossing]))
        potential = _closed_lobe_potentials(word, face_of, i, j, anchor_face=tail_face)
        exponent = potential[tail_face] - potential[head_face]
        # First positive visit is an early overcrossing in the signed Gauss
        # convention; first negative visit is an early undercrossing.
        early_over = word[i] > 0
        poly = ho if early_over else hu
        sign = 1 if sign_char == "+" else -1
        if exponent:
            poly[exponent] = poly.get(exponent, 0) + sign
            poly[0] = poly.get(0, 0) - sign
    return encode_poly(ho), encode_poly(hu)


def _closed_lobe_potentials(word, face_of, i, j, anchor_face):
    """Face potential for the oriented closed lobe along arc interval (i,j].

    For every source arc, L=R+1 when the arc lies on the lobe, otherwise
    L=R.  The chosen anchor is assigned potential zero.
    """
    adjacency = {f: [] for f in set(face_of.values())}
    for arc in range(len(word) + 1):
        right, left = face_of[(arc, 0)], face_of[(arc, 1)]
        delta = 1 if i < arc <= j else 0
        if right == left:
            if delta:
                raise ValueError(f"lobe current is inconsistent on self-adjacent arc {arc}")
            continue
        adjacency[right].append((left, delta))
        adjacency[left].append((right, -delta))
    potential = {anchor_face: 0}
    q = deque([anchor_face])
    while q:
        here = q.popleft()
        for there, delta in adjacency[here]:
            proposed = potential[here] + delta
            if there in potential:
                if potential[there] != proposed:
                    raise ValueError("closed-lobe face-potential equations are inconsistent")
            else:
                potential[there] = proposed
                q.append(there)
    if len(potential) != len(adjacency):
        raise ValueError("source face dual graph is disconnected")
    return potential


def planar_homotopy_polynomials(code):
    """Return planar H_o/H_u over Z[x^±1,y^±1], keyed by (tail,head)."""
    word, signs, ext = code
    regions, face_of = _theta.source_regions(word, signs)
    ext_set = set(ext)
    exterior = [
        f for f, region in enumerate(regions)
        if {arc for arc, _side in region} == ext_set
    ]
    if len(exterior) != 1:
        raise ValueError(f"external arcs do not identify a unique region: {ext}")
    exterior_face = exterior[0]
    tail_face, head_face = face_of[(0, 0)], face_of[(len(word), 1)]
    positions = {v: i for i, v in enumerate(word)}
    ho, hu = {}, {}
    for crossing, sign_char in enumerate(signs, 1):
        i, j = sorted((positions[crossing], positions[-crossing]))
        potential = _closed_lobe_potentials(word, face_of, i, j, anchor_face=exterior_face)
        exponent = (potential[tail_face], potential[head_face])
        early_over = word[i] > 0
        poly = ho if early_over else hu
        sign = 1 if sign_char == "+" else -1
        if exponent != (0, 0):
            poly[exponent] = poly.get(exponent, 0) + sign
            poly[(0, 0)] = poly.get((0, 0), 0) - sign
    return encode_poly(ho), encode_poly(hu)


def sphere_h(code):
    ho, hu = homotopy_polynomials(code)
    if ho != hu:
        raise AssertionError(f"sphere H_o != H_u: H_o={ho} H_u={hu}")
    return ho


def transform(code, name):
    word, signs, ext = code
    if name in ("identity", "id"):
        return code
    if name in ("change_sign", "sym"):
        return word, "".join("-" if s == "+" else "+" for s in signs), ext
    if name in ("mirror", "mir"):
        return tuple(-x for x in word), "".join("-" if s == "+" else "+" for s in signs), ext
    if name in ("mir_sym", "rotation", "rot"):
        return tuple(-x for x in word), signs, ext
    if name in ("reverse", "rev"):
        new_word = tuple(reversed(word))
        mapping, new_signs = {}, []
        for x in new_word:
            label = abs(x)
            if label not in mapping:
                mapping[label] = len(mapping) + 1
                new_signs.append(signs[label - 1])
        new_word = tuple((1 if x > 0 else -1) * mapping[abs(x)] for x in new_word)
        n = max((abs(x) for x in word), default=0)
        new_ext = tuple(2 * n - x for x in reversed(ext))
        return new_word, "".join(new_signs), new_ext
    if name in ("reverse_mirror", "rev_mir"):
        return transform(transform(code, "mirror"), "reverse")
    if name in ("reverse_change_sign", "rev_sym"):
        return transform(transform(code, "change_sign"), "reverse")
    if name in ("reverse_mir_sym", "rev_mir_sym"):
        return transform(transform(code, "mir_sym"), "reverse")
    raise ValueError(name)


def poly_to_str(poly, var="x"):
    if not poly:
        return "0"
    parts = []
    for e, c in sorted(poly.items()):
        term = "1" if e == 0 else var if e == 1 else f"{var}^{e}"
        parts.append(f"{c:+d}*{term}")
    return " ".join(parts).lstrip("+").replace("*1", "")
