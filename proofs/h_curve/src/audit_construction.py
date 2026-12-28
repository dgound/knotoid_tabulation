#!/usr/bin/env python3
"""Independent checks of the H-curve projection and its Wirtinger relations."""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

EDGES = ("zero", "plus_tail", "plus_head", "minus_tail", "minus_head")

def face_cycles_for_diagram(visits, signs):
    """Independent vertex-port permutation for the original planar diagram."""
    n = len(signs)
    if len(visits) != 2 * n or Counter(visits) != Counter(list(range(1, n + 1)) + list(range(-1, -n - 1, -1))):
        raise ValueError("invalid signed Gauss word")
    locations = {"over": {}, "under": {}}
    for pos, value in enumerate(visits):
        locations["over" if value > 0 else "under"][abs(value)] = pos
    cyclic = {}
    for crossing in range(1, n + 1):
        o, u = locations["over"][crossing], locations["under"][crossing]
        o_in, o_out = (o, 1), (o + 1, 0)
        u_in, u_out = (u, 1), (u + 1, 0)
        cyclic[("cross", crossing)] = ([o_out, u_out, o_in, u_in] if signs[crossing - 1] == "+"
                                        else [o_out, u_in, o_in, u_out])
    cyclic[("tail", 0)] = [(0, 0)]
    cyclic[("head", 0)] = [(2 * n, 1)]
    owner = {}
    for vertex, ports in cyclic.items():
        for port in ports:
            if port in owner:
                raise ValueError("repeated half-edge port")
            owner[port] = vertex
    expected = {(arc, side) for arc in range(2 * n + 1) for side in (0, 1)}
    if set(owner) != expected:
        raise ValueError("missing half-edge port")
    next_port = {}
    for vertex, ports in cyclic.items():
        for i, (arc, side) in enumerate(ports):
            opposite = (arc, 1 - side)
            around = cyclic[owner[opposite]]
            next_port[(arc, side)] = around[(around.index(opposite) + 1) % len(around)]
    faces, unseen = [], set(expected)
    while unseen:
        start = min(unseen)
        walk, port = [], start
        while port in unseen:
            unseen.remove(port)
            walk.append(port)
            port = next_port[port]
        if port != start:
            raise ValueError("nonclosing face walk")
        faces.append(walk)
    return faces

def source_routes(code):
    visits, signs, exterior = code
    faces = face_cycles_for_diagram(visits, signs)
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    tail_face, head_face = face_of[(0, 0)], face_of[(2 * len(signs), 1)]
    target_faces = [i for i, face in enumerate(faces) if {arc for arc, _ in face} == set(exterior)]
    if len(target_faces) != 1:
        raise ValueError(f"exterior region matches {len(target_faces)} face walks")
    exterior_face = target_faces[0]
    dual = {i: [] for i in range(len(faces))}
    for arc in range(2 * len(signs) + 1):
        left, right = face_of[(arc, 0)], face_of[(arc, 1)]
        if left != right:
            dual[left].append((right, arc))
            dual[right].append((left, arc))
    def route(start, goal):
        todo, parent, via = [start], {start: None}, {}
        while todo:
            face = todo.pop(0)
            if face == goal:
                break
            for nxt, arc in dual[face]:
                if nxt not in parent:
                    parent[nxt] = face
                    via[nxt] = arc
                    todo.append(nxt)
        if goal not in parent:
            raise ValueError("dual route to exterior missing")
        arcs, face = [], goal
        while parent[face] is not None:
            arcs.append(via[face])
            face = parent[face]
        return list(reversed(arcs))
    tail_path, head_path = route(tail_face, exterior_face), route(head_face, exterior_face)
    seq = tail_path + list(reversed(head_path))
    current, events = tail_face, []
    for j, arc in enumerate(seq):
        right, left = face_of[(arc, 0)], face_of[(arc, 1)]
        if current == right:
            delta, nxt = 1, left
        elif current == left:
            delta, nxt = -1, right
        else:
            raise ValueError("route events are not face-contiguous")
        events.append({"event": j, "arc": arc, "delta": delta,
                       "branch": "tail" if j < len(tail_path) else "head"})
        current = nxt
    if current != head_face:
        raise ValueError("routes do not connect endpoint regions")
    return {"tail_to_exterior": tail_path, "head_to_exterior": head_path,
            "tail_face": tail_face, "head_face": head_face,
            "exterior_face": exterior_face, "events": events, "face_count": len(faces)}

def _rotate_hgraph(edge_words, signs, tail_reversed, head_reversed, infinity_order):
    occurrences = defaultdict(dict)
    for edge, word in edge_words.items():
        for pos, visit in enumerate(word):
            role = "over" if visit > 0 else "under"
            if role in occurrences[abs(visit)]:
                raise ValueError("duplicate crossing role in H graph")
            occurrences[abs(visit)][role] = (edge, pos)
    rotation = {}
    for crossing, sign in enumerate(signs, 1):
        oe, op = occurrences[crossing]["over"]
        ue, up = occurrences[crossing]["under"]
        oi, oo = (oe, op, 1), (oe, op + 1, 0)
        ui, uo = (ue, up, 1), (ue, up + 1, 0)
        rotation[("x", crossing)] = ([oo, uo, oi, ui] if sign == "+" else [oo, ui, oi, uo])
    tail = [("zero", 0, 0), ("plus_tail", 0, 0), ("minus_tail", 0, 0)]
    head = [("zero", len(edge_words["zero"]), 1),
            ("minus_head", len(edge_words["minus_head"]), 1),
            ("plus_head", len(edge_words["plus_head"]), 1)]
    infinity = [("plus_tail", len(edge_words["plus_tail"]), 1),
                ("plus_head", 0, 0), ("minus_head", 0, 0),
                ("minus_tail", len(edge_words["minus_tail"]), 1)]
    if tail_reversed:
        tail = [tail[0], tail[2], tail[1]]
    if head_reversed:
        head = [head[0], head[2], head[1]]
    infinity = [infinity[0]] + [infinity[i] for i in infinity_order[1:]]
    rotation.update({("tail", 0): tail, ("head", 0): head, ("inf", 0): infinity})
    return rotation

def audit_hgraph_geometry(edge_words, signs, exterior, original_n, tail_reversed,
                          head_reversed, infinity_order):
    rotation = _rotate_hgraph(edge_words, signs, tail_reversed, head_reversed, infinity_order)
    owner = {}
    for vertex, ports in rotation.items():
        for port in ports:
            if port in owner:
                raise ValueError("duplicate H-graph dart")
            owner[port] = vertex
    expected = {(edge, i, side) for edge, word in edge_words.items()
                for i in range(len(word) + 1) for side in (0, 1)}
    if set(owner) != expected:
        raise ValueError("unmatched H-graph darts")
    def opposite(port):
        return (port[0], port[1], 1 - port[2])
    successor = {}
    for ports in rotation.values():
        for index, port in enumerate(ports):
            successor[port] = ports[(index + 1) % len(ports)]
    face_step = {port: successor[opposite(port)] for port in expected}
    faces, unseen = [], set(expected)
    while unseen:
        start = min(unseen)
        walk, port = [], start
        while port in unseen:
            unseen.remove(port)
            walk.append(port)
            port = face_step[port]
        if port != start:
            raise ValueError("H-graph face walk does not close")
        faces.append(walk)
    face_of = {dart: i for i, face in enumerate(faces) for dart in face}
    parent = list(range(len(faces)))
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[b] = a
    for edge, word in edge_words.items():
        if edge == "zero":
            continue
        for arc in range(len(word) + 1):
            union(face_of[(edge, arc, 0)], face_of[(edge, arc, 1)])
    inf_ports = rotation[("inf", 0)]
    sectors = [face_of[opposite(port)] for port in inf_ports]
    for face in sectors[1:]:
        union(sectors[0], face)
    outer = find(sectors[0])
    boundary, original_arc = set(), 0
    zero = edge_words["zero"]
    for segment in range(len(zero) + 1):
        if any(find(face_of[("zero", segment, side)]) == outer for side in (0, 1)):
            boundary.add(original_arc)
        if segment < len(zero) and abs(zero[segment]) <= original_n:
            original_arc += 1
    return {"face_count": len(faces), "expected_face_count": len(signs) + 4,
            "genus_zero": len(faces) == len(signs) + 4,
            "merged_exterior_boundary": sorted(boundary),
            "exterior_matches_source": sorted(boundary) == sorted(exterior)}

def rebuild_edge_words(code, embedding):
    visits, signs, exterior = code
    routes = source_routes(code)
    events = routes["events"]
    order_choices = embedding["order_choices"]
    blocks_by_arc = defaultdict(list)
    output_signs = list(signs)
    plus_tail, plus_head, minus_tail, minus_head = [], [], [], []
    for event in events:
        j, arc, delta = event["event"], event["arc"], event["delta"]
        upper, lower = len(signs) + 2 * j + 1, len(signs) + 2 * j + 2
        block = [-upper, lower] if delta == 1 else [lower, -upper]
        blocks_by_arc[arc].append((j, block))
        output_signs.extend(("-" if delta == 1 else "+", "+" if delta == 1 else "-"))
        if event["branch"] == "tail":
            plus_tail.append(upper); minus_tail.append(-lower)
        else:
            plus_head.append(upper); minus_head.append(-lower)
    zero = []
    lane_order_audit = []
    for arc in range(len(visits) + 1):
        items = blocks_by_arc.get(arc, [])
        default_order = [j for j, _ in items]
        order = order_choices.get(str(arc), default_order)
        if sorted(order) != sorted(default_order):
            raise ValueError(f"lane-order mismatch on zero-edge arc {arc}")
        lane_order_audit.append({"arc": arc, "events": default_order, "order": order})
        for event_id in order:
            zero.extend(next(block for j, block in items if j == event_id))
        if arc < len(visits):
            zero.append(visits[arc])
    result = {"zero": zero, "plus_tail": plus_tail, "plus_head": plus_head,
              "minus_tail": minus_tail, "minus_head": minus_head}
    if result != embedding["edge_words"]:
        raise ValueError("rebuilt auxiliary crossing insertions differ from H edge words")
    if output_signs != embedding["signs"]:
        raise ValueError("rebuilt H crossing signs differ")
    return routes, result, output_signs, lane_order_audit

def independent_relators(edge_words, signs):
    generator_names, crossing = {}, defaultdict(dict)
    next_id = 1
    for edge in EDGES:
        word = edge_words[edge]
        current = next_id
        generator_names[edge] = [current]
        next_id += 1
        for visit in word:
            crossing_id = abs(visit)
            if visit > 0:
                crossing[crossing_id]["over"] = current
            else:
                crossing[crossing_id]["under_in"] = current
                current = next_id
                next_id += 1
                crossing[crossing_id]["under_out"] = current
                generator_names[edge].append(current)
    relations = []
    for crossing_id, sign in enumerate(signs, 1):
        o = crossing[crossing_id]["over"]
        u = crossing[crossing_id]["under_in"]
        v = crossing[crossing_id]["under_out"]
        relations.append([-o, u, o, -v] if sign == "+" else [o, u, -o, -v])
    relations += [
        [generator_names["zero"][0], generator_names["minus_tail"][0], generator_names["plus_tail"][0]],
        [-generator_names["zero"][-1], -generator_names["plus_head"][-1], -generator_names["minus_head"][-1]],
        [generator_names["minus_tail"][-1], generator_names["plus_tail"][-1],
         -generator_names["plus_head"][0], -generator_names["minus_head"][0]],
    ]
    return generator_names, relations
