"""Small, dependency-free model for a planar knotoid diagram.

``code`` records the crossings met along the oriented interval.  Arc 0 runs
from the tail to the first visit, arc ``j`` joins visits ``j-1`` and ``j``,
and arc ``2*n`` runs from the last visit to the head.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import json
from typing import Any


HalfEdge = tuple[int, int]  # (arc id, endpoint: 0 at source, 1 at target)
Vertex = str | int


@dataclass(frozen=True)
class Diagram:
    code: tuple[int, ...]
    signs: tuple[int, ...]
    exterior: tuple[int, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "code", tuple(self.code))
        object.__setattr__(self, "signs", tuple(self.signs))
        object.__setattr__(self, "exterior", tuple(self.exterior))
        if any(type(x) is not int for x in self.code + self.signs + self.exterior):
            raise ValueError("code, signs, and exterior entries must be integers")
        n = len(self.signs)
        if len(self.code) != 2 * n:
            raise ValueError("code must contain exactly two visits per crossing")
        counts = Counter(self.code)
        expected = {x for k in range(1, n + 1) for x in (k, -k)}
        if set(counts) != expected or any(v != 1 for v in counts.values()):
            raise ValueError("signed code must contain each of +1..+n and -1..-n once")
        if any(s not in (-1, 1) for s in self.signs):
            raise ValueError("crossing signs must be +1 or -1")
        if any(a < 0 or a > 2 * n for a in self.exterior):
            raise ValueError("exterior arc ids must be in 0..2n")
        if len(set(self.exterior)) != len(self.exterior):
            raise ValueError("exterior arc ids must not be repeated")

    @property
    def n(self) -> int:
        return len(self.signs)

    @property
    def ends(self) -> dict[int, tuple[Vertex, Vertex]]:
        """Endpoints of each directed arc, ordered source then target."""
        out: dict[int, tuple[Vertex, Vertex]] = {
            0: ("tail", abs(self.code[0]) if self.n else "head")
        }
        for arc in range(1, 2 * self.n):
            out[arc] = (abs(self.code[arc - 1]), abs(self.code[arc]))
        out[2 * self.n] = (abs(self.code[-1]) if self.n else "tail", "head")
        return out

    @property
    def vertices(self) -> tuple[Vertex, ...]:
        return ("tail", "head", *range(1, self.n + 1))

    @property
    def rotation(self) -> dict[Vertex, list[HalfEdge]]:
        """CCW cyclic order of endpoint half-edges at each vertex."""
        occurrences: dict[int, dict[str, int]] = {
            c: {} for c in range(1, self.n + 1)
        }
        for i, c in enumerate(self.code):
            occurrences[abs(c)]["over" if c > 0 else "under"] = i
        result: dict[Vertex, list[HalfEdge]] = {
            "tail": [(0, 0)], "head": [(2 * self.n, 1)]
        }
        for c, positions in occurrences.items():
            oi, ui = positions["over"], positions["under"]
            o_in, o_out = (oi, 1), (oi + 1, 0)
            u_in, u_out = (ui, 1), (ui + 1, 0)
            if self.signs[c - 1] == 1:
                result[c] = [o_out, u_out, o_in, u_in]
            else:
                result[c] = [o_out, u_in, o_in, u_out]
        return result

    @property
    def faces(self) -> tuple[tuple[HalfEdge, ...], ...]:
        """Face boundary walks, each state traversing its arc from that end.

        The successor is sigma_inverse(alpha(h)); this convention enumerates
        the face on the left of each directed traversal.
        """
        rotations = self.rotation
        sigma_prev: dict[HalfEdge, HalfEdge] = {}
        for order in rotations.values():
            for i, h in enumerate(order):
                sigma_prev[h] = order[(i - 1) % len(order)]
        alpha = lambda h: (h[0], 1 - h[1])
        unseen = {(a, e) for a in range(2 * self.n + 1) for e in (0, 1)}
        faces: list[tuple[HalfEdge, ...]] = []
        while unseen:
            start = min(unseen)
            walk: list[HalfEdge] = []
            h = start
            while h in unseen:
                unseen.remove(h)
                walk.append(h)
                h = sigma_prev[alpha(h)]
            if h != start:
                raise ValueError("rotation system does not define disjoint face walks")
            faces.append(tuple(walk))
        return tuple(faces)

    @property
    def exterior_index(self) -> int:
        target = set(self.exterior)
        matches = [i for i, face in enumerate(self.faces)
                   if {arc for arc, _ in face} == target]
        if not matches:
            raise ValueError("exterior arc set does not match any face")
        if len(matches) != 1:
            raise ValueError("exterior arc set matches multiple faces")
        return matches[0]

    @property
    def euler_characteristic(self) -> int:
        return len(self.vertices) - (2 * self.n + 1) + len(self.faces)

    def check_planar(self) -> None:
        if self.euler_characteristic != 2:
            raise ValueError(
                f"rotation system is nonplanar: V-E+F={self.euler_characteristic}, expected 2"
            )

    @staticmethod
    def corner_contribution(vertex: Vertex) -> int:
        """Quarter-turn contribution at a vertex: crossing +1, tip -2."""
        return -2 if vertex in ("tail", "head") else 1

    @classmethod
    def from_json(cls, value: str | dict[str, Any]) -> "Diagram":
        data = json.loads(value) if isinstance(value, str) else value
        return cls(tuple(data["code"]), tuple(data["signs"]), tuple(data["exterior"]))


def _parse_ints(field: str) -> tuple[int, ...]:
    field = field.strip()
    if not field:
        return ()
    try:
        value = json.loads(field)
        if isinstance(value, list):
            return tuple(value)
    except json.JSONDecodeError:
        pass
    return tuple(int(x) for x in field.replace(",", " ").split())


def parse_tsv_line(line: str) -> Diagram:
    """Parse the first three TSV columns as code, signs, and exterior lists."""
    columns = line.rstrip("\r\n").split("\t")
    if len(columns) < 3:
        raise ValueError("TSV line must have at least three columns")
    code, sign_field, exterior = columns[:3]
    signs = tuple(1 if c == "+" else -1 for c in sign_field.strip()) if all(
        c in "+-" for c in sign_field.strip()
    ) else _parse_ints(sign_field)
    return Diagram(_parse_ints(code), signs, _parse_ints(exterior))
