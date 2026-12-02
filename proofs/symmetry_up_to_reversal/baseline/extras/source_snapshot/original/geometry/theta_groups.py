#!/usr/bin/env python3
"""Build labelled theta diagrams and bounded restricted Hom-counts.

This module is deliberately self-contained (standard library only).  The
source-to-theta routines follow the audited conventions in
``tmp/independent_equivalence/independent_final_audit/diagram_audit.py`` but
do not import that script, whose top-level audit writes files.  Counts are
reported as complete only after exhaustive search; a resource limit returns
``status='incomplete'`` and ``raw_count=None``.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from itertools import permutations
from time import monotonic
from typing import Iterable, Sequence

Permutation = tuple[int, ...]
Word = tuple[int, ...]
Relator = tuple[int, ...]


@dataclass(frozen=True)
class ThetaDiagram:
    source_word: tuple[int, ...]
    source_signs: str
    shortcut_path: tuple[int, ...]
    shortcut_steps: tuple[dict, ...]
    edge_words: tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]
    signs: str
    crossing_relators: tuple[tuple[int, ...], ...]
    tail_relator: tuple[int, ...]
    head_relator: tuple[int, ...]
    edge_generators: tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]
    tail_generators: tuple[int, int, int]
    head_generators: tuple[int, int, int]
    faces: int
    euler_characteristic: int
    reversed_orientation: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def relators(self) -> tuple[Relator, ...]:
        return self.crossing_relators + (self.tail_relator, self.head_relator)


@dataclass(frozen=True)
class CountResult:
    group: str
    status: str
    raw_count: int | None
    normalized_count: int
    node_count: int
    elapsed_seconds: float
    completed_cases: int
    total_cases: int
    case_counts: tuple[dict, ...]
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _free_reduce(word: Iterable[int]) -> Word:
    out: list[int] = []
    for x in word:
        if out and out[-1] == -x:
            out.pop()
        else:
            out.append(x)
    return tuple(out)


def source_regions(word: Sequence[int], signs: str):
    """Return face boundary darts and the face on each side of each source arc."""
    word = tuple(word)
    n = len(signs)
    if len(word) != 2 * n:
        raise ValueError("a source Gauss word must have two visits per crossing")
    if set(abs(x) for x in word) != set(range(1, n + 1)):
        raise ValueError("crossing labels must be exactly 1..len(signs)")
    for label in range(1, n + 1):
        visits = [x for x in word if abs(x) == label]
        if sorted(visits) != [-label, label]:
            raise ValueError(f"crossing {label} must occur once over and once under")
    if any(s not in "+-" for s in signs):
        raise ValueError("crossing signs must contain only '+' and '-'")

    rotation: list[list[tuple[int, int]]] = [[(0, 0)], [(len(word), 1)]]
    for label, sign in enumerate(signs, 1):
        over, under = word.index(label), word.index(-label)
        oi, oo = (over, 1), (over + 1, 0)
        ui, uo = (under, 1), (under + 1, 0)
        rotation.append([oo, uo, oi, ui] if sign == "+" else [oo, ui, oi, uo])
    successor = {cycle[i]: cycle[(i + 1) % len(cycle)]
                 for cycle in rotation for i in range(len(cycle))}
    remaining = set(successor)
    regions: list[list[tuple[int, int]]] = []
    region_of: dict[tuple[int, int], int] = {}
    while remaining:
        start = min(remaining)
        dart = start
        region: list[tuple[int, int]] = []
        while dart not in region_of:
            region_of[dart] = len(regions)
            remaining.remove(dart)
            region.append(dart)
            dart = successor[(dart[0], 1 - dart[1])]
        if dart != start:
            raise ValueError("source rotation system has a non-circular face walk")
        regions.append(region)
    if len(regions) != n + 1:
        raise ValueError(f"source diagram fails planar Euler check: {len(regions)} faces, expected {n+1}")
    return regions, region_of


def _shortest_dual_path(word: Sequence[int], signs: str, region_of: dict) -> tuple[int, ...]:
    """Deterministic shortest tail-to-head path in the source face dual."""
    start = region_of[(0, 0)]
    target = region_of[(len(word), 1)]
    if start == target:
        return ()
    adjacency: dict[int, list[tuple[int, int]]] = {}
    for arc in range(len(word) + 1):
        right, left = region_of[(arc, 0)], region_of[(arc, 1)]
        if right == left:
            continue
        adjacency.setdefault(right, []).append((arc, left))
        adjacency.setdefault(left, []).append((arc, right))
    for entries in adjacency.values():
        entries.sort()
    todo = deque([start])
    parent: dict[int, tuple[int, int] | None] = {start: None}
    while todo:
        here = todo.popleft()
        for arc, there in adjacency.get(here, ()):
            if there in parent:
                continue
            parent[there] = (here, arc)
            if there == target:
                todo.clear()
                break
            todo.append(there)
    if target not in parent:
        raise ValueError("no dual path joins the endpoint regions")
    path: list[int] = []
    here = target
    while here != start:
        previous, arc = parent[here]  # type: ignore[misc]
        path.append(arc)
        here = previous
    path.reverse()
    if len(path) != len(set(path)):
        raise AssertionError("shortest dual path unexpectedly revisits a source arc")
    return tuple(path)


def _theta_face_count(words: Sequence[Sequence[int]], signs: str,
                      reversed_orientation: bool) -> int:
    """Compute faces of the projected theta graph from its rotation system."""
    n = len(signs)
    # Each crossing has four named half-edges in cyclic order.
    rotations: dict[tuple, list[tuple]] = {}
    edge_mate: dict[tuple, tuple] = {}
    for edge_index, edge_word in enumerate(words):
        nodes = [("T", edge_index)] + [("X", abs(v)) for v in edge_word] + [("H", edge_index)]
        # Segment half-edges are unique by edge and segment index.
        starts = [("s", edge_index, j, 0) for j in range(len(nodes) - 1)]
        ends = [("s", edge_index, j, 1) for j in range(len(nodes) - 1)]
        for a, b in zip(starts, ends):
            edge_mate[a], edge_mate[b] = b, a
        # Attach segment ends to the corresponding endpoint or crossing port.
        if edge_index == 0:
            rotations.setdefault(("T",), []).append(starts[0])
            rotations.setdefault(("H",), []).append(ends[-1])
        else:
            rotations[("T",)].append(starts[0])
            rotations[("H",)].append(ends[-1])
        for j, visit in enumerate(edge_word, 1):
            incoming, outgoing = ends[j - 1], starts[j]
            role = "over" if visit > 0 else "under"
            # The local crossing rotation is assembled below in crossing order.
            rotations.setdefault(("X", abs(visit), role + "-in"), []).append(incoming)
            rotations.setdefault(("X", abs(visit), role + "-out"), []).append(outgoing)
    # Replace the endpoint temporary lists by the required counterclockwise
    # edge-label order from the presentation's vertex relations.
    torder = [0, 1, 2] if reversed_orientation else [0, 2, 1]
    horder = [0, 2, 1] if reversed_orientation else [0, 1, 2]
    rotations[("T",)] = [rotations[("T",)][i] for i in torder]
    rotations[("H",)] = [rotations[("H",)][i] for i in horder]
    next_at_vertex: dict[tuple, tuple] = {}
    for vertex, order in rotations.items():
        if vertex[0] == "X":
            continue
        for j, dart in enumerate(order):
            next_at_vertex[dart] = order[(j + 1) % len(order)]
    for label, sign in enumerate(signs, 1):
        oo = rotations[("X", label, "over-out")][0]
        oi = rotations[("X", label, "over-in")][0]
        uo = rotations[("X", label, "under-out")][0]
        ui = rotations[("X", label, "under-in")][0]
        order = [oo, uo, oi, ui] if sign == "+" else [oo, ui, oi, uo]
        for j, dart in enumerate(order):
            next_at_vertex[dart] = order[(j + 1) % 4]
    # A face step crosses an edge and turns to the next counterclockwise dart.
    face_next = {dart: next_at_vertex[edge_mate[dart]] for dart in edge_mate}
    remaining = set(face_next)
    faces = 0
    while remaining:
        faces += 1
        start = min(remaining)
        dart = start
        while dart in remaining:
            remaining.remove(dart)
            dart = face_next[dart]
        if dart != start:
            raise ValueError("theta rotation system has an invalid face permutation")
    return faces


def _presentation(words: Sequence[Sequence[int]], signs: str,
                  reversed_orientation: bool):
    occurrence: dict[int, dict[str, int]] = {}
    starts: list[int] = []
    ends: list[int] = []
    edge_generators: list[list[int]] = []
    number = 1
    for edge_word in words:
        starts.append(number)
        gens = [number]
        for visit in edge_word:
            item = occurrence.setdefault(abs(visit), {})
            if visit > 0:
                if "over" in item:
                    raise ValueError(f"crossing {abs(visit)} has two over-visits")
                item["over"] = number
            else:
                if "incoming" in item:
                    raise ValueError(f"crossing {abs(visit)} has two under-visits")
                item["incoming"] = number
                number += 1
                gens.append(number)
                item["outgoing"] = number
        ends.append(number)
        edge_generators.append(gens)
        number += 1
    if set(occurrence) != set(range(1, len(signs) + 1)):
        raise ValueError("theta edge words and crossing signs disagree")
    crossings: list[Relator] = []
    for label, sign in enumerate(signs, 1):
        item = occurrence[label]
        if set(item) != {"over", "incoming", "outgoing"}:
            raise ValueError(f"crossing {label} is missing an over/under visit")
        over, incoming, outgoing = item["over"], item["incoming"], item["outgoing"]
        exponent = -1 if sign == "+" else 1
        crossings.append((exponent * over, incoming, -exponent * over, -outgoing))
    torder = [0, 1, 2] if reversed_orientation else [0, 2, 1]
    horder = [0, 2, 1] if reversed_orientation else [0, 1, 2]
    tail = tuple(starts[i] for i in torder)
    head = tuple(-ends[i] for i in horder)
    return tuple(crossings), tail, head, tuple(tuple(x) for x in edge_generators)


def build_theta(word: Sequence[int], signs: str, *, path: Sequence[int] | None = None,
                 reversed_orientation: bool = False) -> ThetaDiagram:
    """Build the labelled theta diagram from a source diagram.

    If ``path`` is omitted, choose the deterministic shortest path in the
    source face dual.  A supplied path is a sequence of zero-based source arc
    indices and is retained in the returned certificate.
    """
    word = tuple(word)
    _, face = source_regions(word, signs)
    route = tuple(path) if path is not None else _shortest_dual_path(word, signs, face)
    current = face[(0, 0)]
    insertions: dict[int, list[int]] = {}
    upper: list[int] = []
    lower: list[int] = []
    new_signs = signs
    steps: list[dict] = []
    for j, arc in enumerate(route):
        if arc < 0 or arc > len(word):
            raise ValueError(f"shortcut arc index {arc} is out of range")
        right, left = face[(arc, 0)], face[(arc, 1)]
        if right == left or current not in (right, left):
            raise ValueError(f"shortcut path is not a dual walk at source arc {arc}")
        delta = 1 if current == right else -1
        destination = left if delta == 1 else right
        upper_label, lower_label = len(signs) + 2 * j + 1, len(signs) + 2 * j + 2
        visits = [-upper_label, lower_label] if delta == 1 else [lower_label, -upper_label]
        insertions.setdefault(arc, []).extend(visits)
        upper.append(upper_label)
        lower.append(-lower_label)
        new_signs += "-+" if delta == 1 else "+-"
        steps.append({"arc": arc, "delta": delta, "from_face": current,
                      "to_face": destination, "inserted_visits": visits,
                      "added_signs": "-+" if delta == 1 else "+-"})
        current = destination
    if current != face[(len(word), 1)]:
        raise ValueError("shortcut path does not end in the head endpoint region")
    if len(route) != len(set(route)):
        raise ValueError("shortcut path revisits a source arc")
    zero: list[int] = []
    for arc in range(len(word) + 1):
        zero.extend(insertions.get(arc, ()))
        if arc < len(word):
            zero.append(word[arc])
    words = (zero, upper, lower)
    if reversed_orientation:
        words = tuple(list(reversed(edge)) for edge in words)
    crossings, tail, head, edge_gens = _presentation(words, new_signs, reversed_orientation)
    face_count = _theta_face_count(words, new_signs, reversed_orientation)
    expected_faces = len(new_signs) + 3
    if face_count != expected_faces:
        raise ValueError(f"theta diagram fails Euler check: {face_count} faces, expected {expected_faces}")
    euler = (len(new_signs) + 2) - (2 * len(new_signs) + 3) + face_count
    if euler != 2:
        raise ValueError(f"theta projection Euler characteristic is {euler}, expected 2")
    tail_edges = tuple(edge_gens[i][0] for i in range(3))
    head_edges = tuple(edge_gens[i][-1] for i in range(3))
    # Publicly useful order is always zero, plus, minus, independent of the
    # product order used in the vertex relators.
    return ThetaDiagram(word, signs, route, tuple(steps), tuple(tuple(x) for x in words),
                        new_signs, crossings, tail, head, edge_gens,
                        tail_edges, head_edges, face_count, euler,
                        reversed_orientation)


def _all_permutations(n: int) -> tuple[Permutation, ...]:
    return tuple(permutations(range(1, n + 1)))


def _identity(n: int) -> Permutation:
    return tuple(range(1, n + 1))


def _mul(p: Permutation, q: Permutation) -> Permutation:
    return tuple(p[x - 1] for x in q)


def _inv(p: Permutation) -> Permutation:
    out = [0] * len(p)
    for i, value in enumerate(p, 1):
        out[value - 1] = i
    return tuple(out)


def _conj(p: Permutation, q: Permutation) -> Permutation:
    return _mul(_mul(p, q), _inv(p))


def _eval_word(word: Sequence[int], assignment: dict[int, Permutation], n: int) -> Permutation:
    value = _identity(n)
    for letter in word:
        generator = assignment[abs(letter)]
        value = _mul(value, generator if letter > 0 else _inv(generator))
    return value


def _subgroup_order(gens: Sequence[Permutation], n: int) -> int:
    identity = _identity(n)
    seen = {identity}
    todo = [identity]
    while todo:
        here = todo.pop()
        for generator in gens:
            value = _mul(here, generator)
            if value not in seen:
                seen.add(value)
                todo.append(value)
    return len(seen)


def _conjugacy_class(anchor: Permutation, group: Sequence[Permutation]) -> frozenset[Permutation]:
    return frozenset(_conj(g, anchor) for g in group)


def _infer_unique(relator: Sequence[int], assignment: dict[int, Permutation], n: int):
    """Infer a missing generator appearing in exactly one literal position."""
    word = _free_reduce(relator)
    unknown = [(i, letter) for i, letter in enumerate(word) if abs(letter) not in assignment]
    if len(unknown) != 1:
        return None
    index, letter = unknown[0]
    left = _eval_word(word[:index], assignment, n)
    right = _eval_word(word[index + 1:], assignment, n)
    # L * x^e * R = 1, so x^e = L^-1 * R^-1.
    value = _mul(_inv(left), _inv(right))
    if letter < 0:
        value = _inv(value)
    return abs(letter), value


class _LimitReached(Exception):
    pass


class _Counter:
    def __init__(self, diagram: ThetaDiagram, n: int,
                 edge_domains: dict[int, frozenset[Permutation]],
                 target_head_order: int, target_tail_order: int,
                 max_nodes: int, deadline: float | None):
        self.diagram = diagram
        self.n = n
        self.domains = edge_domains
        self.target_head_order = target_head_order
        self.target_tail_order = target_tail_order
        self.max_nodes = max_nodes
        self.deadline = deadline
        self.nodes = 0
        self.successes = 0
        self.witness: dict[int, Permutation] | None = None
        self.stopped = False
        self.reason: str | None = None

    def _tick(self):
        if self.deadline is not None and monotonic() >= self.deadline:
            self.reason = "time_limit"
            raise _LimitReached
        if self.nodes >= self.max_nodes:
            self.reason = "node_limit"
            raise _LimitReached
        self.nodes += 1

    def _propagate(self, assignment: dict[int, Permutation]) -> bool:
        changed = True
        while changed:
            changed = False
            for relator in self.diagram.relators:
                if all(abs(x) in assignment for x in relator):
                    if _eval_word(relator, assignment, self.n) != _identity(self.n):
                        return False
                    continue
                inferred = _infer_unique(relator, assignment, self.n)
                if inferred is None:
                    continue
                variable, value = inferred
                if value not in self.domains[variable]:
                    return False
                assignment[variable] = value
                changed = True
        return True

    def _search(self, assignment: dict[int, Permutation]):
        self._tick()
        if not self._propagate(assignment):
            return
        unassigned = [v for v in self.domains if v not in assignment]
        if not unassigned:
            # Validate every original relator again at the acceptance boundary.
            if any(_eval_word(r, assignment, self.n) != _identity(self.n)
                   for r in self.diagram.relators):
                raise AssertionError("accepted assignment failed an original relator")
            tail_order = _subgroup_order(
                [assignment[x] for x in self.diagram.tail_generators], self.n)
            if tail_order != self.target_tail_order:
                return
            head_order = _subgroup_order(
                [assignment[x] for x in self.diagram.head_generators], self.n)
            if head_order == self.target_head_order:
                self.successes += 1
                if self.witness is None:
                    self.witness = dict(assignment)
            return
        # Choose the most constrained variable first, with stable tie-breaking.
        variable = min(unassigned, key=lambda v: (len(self.domains[v]),
                                                   -sum(v in r for r in self.diagram.relators), v))
        for value in sorted(self.domains[variable]):
            child = dict(assignment)
            child[variable] = value
            self._search(child)


def _cycle_type(p: Permutation) -> tuple[int, ...]:
    unseen = set(range(1, len(p) + 1))
    parts: list[int] = []
    while unseen:
        start = min(unseen)
        x, length = start, 0
        while x in unseen:
            unseen.remove(x)
            length += 1
            x = p[x - 1]
        parts.append(length)
    return tuple(sorted(parts, reverse=True))


def _normalized_cases(group_name: str, n: int):
    identity = _identity(n)
    group = _all_permutations(n)
    if group_name == "S5":
        g = (2, 3, 4, 1, 5)
        powers = {0: identity, 1: g, 2: _mul(g, g), 3: _mul(_mul(g, g), g)}
        return group, [(ij, powers[i], powers[j])
                       for ij, (i, j) in zip(((1, 1), (1, 2), (2, 1)),
                                             ((1, 1), (1, 2), (2, 1)))], 30, 20, 4
    if group_name == "S6":
        a = (2, 3, 1, 4, 5, 6)      # (123)
        b = (2, 1, 3, 5, 6, 4)      # (12)(456)
        return group, [(("fixed",), a, b)], 240, 24, 18
    raise ValueError("group must be 'S5' or 'S6'")


def restricted_counts(diagram: ThetaDiagram, group: str, *, max_nodes: int = 2_000_000,
                      time_limit_seconds: float | None = 30.0) -> CountResult:
    """Count the selected restricted representations, with an explicit bound."""
    if max_nodes <= 0:
        raise ValueError("max_nodes must be positive")
    if time_limit_seconds is not None and time_limit_seconds <= 0:
        raise ValueError("time_limit_seconds must be positive or None")
    n = 5 if group == "S5" else 6 if group == "S6" else 0
    if not n:
        raise ValueError("group must be 'S5' or 'S6'")
    all_group, normalized, multiplicity, target_head, target_tail = _normalized_cases(group, n)
    start = monotonic()
    deadline = None if time_limit_seconds is None else start + time_limit_seconds
    total_nodes = 0
    normalized_total = 0
    completed_cases = 0
    case_results: list[dict] = []
    reason = None
    complete = True
    edge_starts = diagram.tail_generators
    for case_label, zero_meridian, plus_meridian in normalized:
        centralizer = sum(1 for q in all_group
                          if _mul(q, zero_meridian) == _mul(zero_meridian, q)
                          and _mul(q, plus_meridian) == _mul(plus_meridian, q))
        if len(all_group) // centralizer != multiplicity:
            raise AssertionError("normalization multiplicity disagrees with the common centralizer")
        # The zero, plus and minus edge starts are stored in that label order.
        fixed = {edge_starts[0]: zero_meridian, edge_starts[1]: plus_meridian}
        minus = _infer_unique(diagram.tail_relator, fixed, n)
        if minus is None or minus[0] != edge_starts[2]:
            raise ValueError("tail relator does not solve uniquely for the minus-edge meridian")
        fixed[minus[0]] = minus[1]
        anchors = (zero_meridian, plus_meridian, minus[1])
        tail_order = _subgroup_order(list(anchors), n)
        valid_intrinsic = all(a != _identity(n) for a in anchors)
        if group == "S5":
            valid_intrinsic = valid_intrinsic and tail_order == 4 and any(
                _cycle_type(a) == (4, 1) for a in anchors)
        else:
            valid_intrinsic = (valid_intrinsic and tail_order == 18
                               and _cycle_type(zero_meridian) == (3, 1, 1, 1)
                               and _cycle_type(plus_meridian) == (3, 2, 1))
        if not valid_intrinsic:
            case_results.append({"case": case_label, "normalized_count": 0,
                                 "nodes": 0, "intrinsic_restriction": False})
            completed_cases += 1
            continue
        domains: dict[int, frozenset[Permutation]] = {}
        for edge, anchor in zip(diagram.edge_generators, anchors):
            conjugates = _conjugacy_class(anchor, all_group)
            for variable in edge:
                domains[variable] = conjugates
        counter = _Counter(diagram, n, domains, target_head, target_tail,
                           max_nodes=max_nodes - total_nodes, deadline=deadline)
        try:
            counter._search(fixed)
        except _LimitReached:
            complete = False
            reason = counter.reason
        total_nodes += counter.nodes
        normalized_total += counter.successes
        case_results.append({"case": case_label, "normalized_count": counter.successes,
                             "nodes": counter.nodes,
                             "intrinsic_restriction": True,
                             "witness": ({str(k): list(v) for k, v in counter.witness.items()}
                                         if counter.witness is not None else None),
                             "complete": complete if reason else True})
        if not complete:
            break
        completed_cases += 1
    elapsed = monotonic() - start
    return CountResult(group=group, status="complete" if complete else "incomplete",
                       raw_count=multiplicity * normalized_total if complete else None,
                       normalized_count=normalized_total, node_count=total_nodes,
                       elapsed_seconds=elapsed, completed_cases=completed_cases,
                       total_cases=len(normalized), case_counts=tuple(case_results),
                       reason=reason)


__all__ = ["ThetaDiagram", "CountResult", "build_theta", "source_regions",
           "restricted_counts"]
