#!/usr/bin/env python3
"""Combinatorial H-graph projection pilot; no group enumeration.

Uses the public/source Gauss-code rotation system and a dual-tree route from
both endpoint faces to the selected exterior face. Repeated visits to an old
arc get explicit alternative lane orders, tested by planar Euler characteristic.
"""
from __future__ import annotations
import itertools, json, sys
from collections import Counter, defaultdict, deque
from pathlib import Path

WORK = Path(__file__).resolve().parent
UP = WORK.parents[1]
ROOT = Path("/Users/dimos/Documents/GitHub/knotoid_classification_code")
sys.path.insert(0, str(ROOT / "biquandle_certificates/tools"))
from conversion_audit import rotation_faces, audit_record

RESIDUALS = UP / "resolution_37/w1/planar_residuals.jsonl"
EDGES = ("zero", "plus_tail", "plus_head", "minus_tail", "minus_head")


def code_parts(text):
    visits, signs, ext = text.split("|")
    return list(map(int, visits.split())), list(signs), list(map(int, ext.split()))


def dual_tree_paths(visits, signs, exterior):
    rotation, face_cycles = rotation_faces(visits, signs)
    face_of = {dart: f for f, cycle in enumerate(face_cycles) for dart in cycle}
    n = len(signs)
    tail_face = face_of[(0, 0)]
    head_face = face_of[(2*n, 1)]
    exterior_set = set(exterior)
    ext_faces = [f for f, cycle in enumerate(face_cycles)
                 if {dart[0] for dart in cycle} == exterior_set]
    assert len(ext_faces) == 1, (exterior, ext_faces)
    ext_face = ext_faces[0]
    dual = {f: [] for f in range(len(face_cycles))}
    for arc in range(2*n + 1):
        f0, f1 = face_of[(arc, 0)], face_of[(arc, 1)]
        if f0 != f1:
            dual[f0].append((f1, arc))
            dual[f1].append((f0, arc))

    def bfs(start, goal):
        q = deque([start])
        prev = {start: None}
        via = {}
        while q:
            f = q.popleft()
            if f == goal:
                break
            for g, arc in dual[f]:
                if g not in prev:
                    prev[g] = f
                    via[g] = arc
                    q.append(g)
        assert goal in prev
        arcs = []
        f = goal
        while prev[f] is not None:
            arcs.append(via[f])
            f = prev[f]
        return list(reversed(arcs))

    return {
        "faces": face_cycles, "face_of": face_of,
        "tail_face": tail_face, "head_face": head_face, "exterior_face": ext_face,
        "tail_to_exterior": bfs(tail_face, ext_face),
        "head_to_exterior": bfs(head_face, ext_face),
    }


def path_events(visits, signs, geom):
    face_of = geom["face_of"]
    tail_path = geom["tail_to_exterior"]
    head_path = geom["head_to_exterior"]
    arcs = tail_path + list(reversed(head_path))
    current = geom["tail_face"]
    events = []
    for j, arc in enumerate(arcs):
        right, left = face_of[(arc, 0)], face_of[(arc, 1)]
        assert right != left
        if current == right:
            delta, nxt = 1, left
        elif current == left:
            delta, nxt = -1, right
        else:
            raise AssertionError((j, arc, current, right, left))
        events.append({"event": j, "arc": arc, "delta": delta,
                       "from_face": current, "to_face": nxt,
                       "branch": "tail" if j < len(tail_path) else "head"})
        current = nxt
    assert current == geom["head_face"], (current, geom["head_face"])
    return events


def crossing_sign(delta, which):
    # Matches theta_words/source_geometry: upper is over and lower under
    # for the + crossing, with the pair order reversed when delta changes.
    if which == "upper":
        return "-" if delta == 1 else "+"
    return "+" if delta == 1 else "-"


def vertex_rotations(edge_words):
    # Root-reviewed candidate rotations, listed counterclockwise.
    return {
        "tail": [("zero", 0, 0), ("plus_tail", 0, 0), ("minus_tail", 0, 0)],
        "head": [("zero", len(edge_words["zero"]), 1),
                 ("minus_head", len(edge_words["minus_head"]), 1),
                 ("plus_head", len(edge_words["plus_head"]), 1)],
        "infinity": [("plus_tail", len(edge_words["plus_tail"]), 1),
                     ("plus_head", 0, 0), ("minus_head", 0, 0),
                     ("minus_tail", len(edge_words["minus_tail"]), 1)],
    }


def graph_face_count(edge_words, signs):
    occ = defaultdict(dict)
    for edge, word in edge_words.items():
        for pos, visit in enumerate(word):
            role = "over" if visit > 0 else "under"
            assert role not in occ[abs(visit)]
            occ[abs(visit)][role] = (edge, pos)
    rotations = {}
    for c, sign in enumerate(signs, 1):
        oe, op = occ[c]["over"]
        ue, up = occ[c]["under"]
        oi, oo = (oe, op, 1), (oe, op+1, 0)
        ui, uo = (ue, up, 1), (ue, up+1, 0)
        rotations[("crossing", c)] = [oo, uo, oi, ui] if sign == "+" else [oo, ui, oi, uo]
    vr = vertex_rotations(edge_words)
    rotations.update({("vertex", name): ports for name, ports in vr.items()})
    port_owner = {}
    for vertex, darts in rotations.items():
        for dart in darts:
            assert dart not in port_owner, ("duplicate dart", dart)
            port_owner[dart] = vertex
    expected = {(edge, arc, end)
                for edge, word in edge_words.items()
                for arc in range(len(word)+1) for end in (0, 1)}
    assert set(port_owner) == expected, ("unmatched ports", expected-set(port_owner), set(port_owner)-expected)
    opposite = {}
    for edge, word in edge_words.items():
        for arc in range(len(word)+1):
            opposite[(edge, arc, 0)] = (edge, arc, 1)
            opposite[(edge, arc, 1)] = (edge, arc, 0)
    port_succ = {}
    for vertex, darts in rotations.items():
        for i, dart in enumerate(darts):
            port_succ[dart] = darts[(i+1) % len(darts)]
    next_dart = {dart: port_succ[opposite[dart]] for dart in expected}
    unseen = set(expected)
    faces = []
    while unseen:
        start = next(iter(unseen))
        face, dart = [], start
        while dart in unseen:
            unseen.remove(dart)
            face.append(dart)
            dart = next_dart[dart]
        assert dart == start, ("face walk not closed", dart, start)
        faces.append(face)
    assert set(next_dart.values()) == expected
    return faces, next_dart, rotations


def erased_exterior_boundary(edge_words, faces, rotations, exterior, n_old):
    """Merge faces across auxiliary segments and the infinity vertex sectors."""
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
    opposite = {}
    for edge, word in edge_words.items():
        for arc in range(len(word)+1):
            opposite[(edge, arc, 0)] = (edge, arc, 1)
            opposite[(edge, arc, 1)] = (edge, arc, 0)
            if edge != "zero":
                f0 = face_of[(edge, arc, 0)]
                f1 = face_of[(edge, arc, 1)]
                union(f0, f1)
    # Each sector between consecutive infinity ports is the face reached by
    # entering along the opposite end of the preceding port.
    infinity_ports = rotations[("vertex", "infinity")]
    infinity_sector_faces = [face_of[opposite[port]] for port in infinity_ports]
    for f in infinity_sector_faces[1:]:
        union(infinity_sector_faces[0], f)
    inf_component = find(infinity_sector_faces[0])

    # Every zero-edge segment lies on the original arc indexed by the number
    # of original crossing visits preceding it in the expanded zero word.
    zero_segment_arc = {}
    zero_word = edge_words["zero"]
    old_visits_seen = 0
    for seg in range(len(zero_word)+1):
        zero_segment_arc[seg] = old_visits_seen
        if seg < len(zero_word) and abs(zero_word[seg]) <= n_old:
            old_visits_seen += 1
    boundary = set()
    for seg, old_arc in zero_segment_arc.items():
        if any(find(face_of[("zero", seg, end)]) == inf_component for end in (0, 1)):
            boundary.add(old_arc)
    return sorted(boundary), len({find(i) for i in range(len(faces))})


def segments(edge_words):
    """Give one Wirtinger generator per edge interval between underpasses."""
    gen = {}
    crossing = defaultdict(dict)
    next_id = 1
    for edge in EDGES:
        word = edge_words[edge]
        current = next_id
        gen[edge] = [current]
        next_id += 1
        for visit in word:
            c = abs(visit)
            if visit > 0:
                crossing[c]["over"] = current
            else:
                crossing[c]["under_in"] = current
                current = next_id
                next_id += 1
                crossing[c]["under_out"] = current
                gen[edge].append(current)
    return gen, crossing


def relation_data(edge_words, signs):
    gen, crossing = segments(edge_words)
    crossing_relators = []
    for c, sign in enumerate(signs, 1):
        o = crossing[c]["over"]
        u = crossing[c]["under_in"]
        v = crossing[c]["under_out"]
        rel = [-o, u, o, -v] if sign == "+" else [o, u, -o, -v]
        crossing_relators.append({"crossing": c, "sign": sign, "word": rel})
    tail = [gen["zero"][0], gen["minus_tail"][0], gen["plus_tail"][0]]
    head = [-gen["zero"][-1], -gen["plus_head"][-1], -gen["minus_head"][-1]]
    infinity = [gen["minus_tail"][-1], gen["plus_tail"][-1],
                -gen["plus_head"][0], -gen["minus_head"][0]]
    return {
        "generator_names": {str(k): v for k, v in gen.items()},
        "crossing_relators": crossing_relators,
        "tail_vertex_relator": tail,
        "head_vertex_relator": head,
        "infinity_vertex_relator": infinity,
        "all_relators_are_words_equal_identity": True,
    }


def build_candidate(label, visits, signs, exterior, events, order_choices):
    n = len(signs)
    inserts = defaultdict(list)
    signs_out = list(signs)
    plus_tail, plus_head, minus_tail, minus_head = [], [], [], []
    for ev in events:
        j, arc, delta = ev["event"], ev["arc"], ev["delta"]
        upper, lower = n + 2*j + 1, n + 2*j + 2
        block = [-upper, lower] if delta == 1 else [lower, -upper]
        inserts[arc].append((j, block))
        signs_out.extend((crossing_sign(delta, "upper"), crossing_sign(delta, "lower")))
        target_plus = plus_tail if ev["branch"] == "tail" else plus_head
        target_minus = minus_tail if ev["branch"] == "tail" else minus_head
        target_plus.append(upper)
        target_minus.append(-lower)

    by_arc_order = {}
    for arc, items in inserts.items():
        ids = order_choices.get(str(arc), [j for j, _ in items])
        assert sorted(ids) == sorted(j for j, _ in items)
        by_arc_order[arc] = [block for j in ids for jj, block in items if jj == j]
    zero = []
    for arc in range(len(visits)+1):
        for block in by_arc_order.get(arc, []):
            zero.extend(block)
        if arc < len(visits):
            zero.append(visits[arc])
    edge_words = {
        "zero": zero, "plus_tail": plus_tail, "plus_head": plus_head,
        "minus_tail": minus_tail, "minus_head": minus_head,
    }
    # The added crossings must be ordinary one-over/one-under crossings.
    all_visits = [x for w in edge_words.values() for x in w]
    assert Counter(all_visits) == Counter(list(range(1, len(signs_out)+1)) +
                                          list(range(-1, -len(signs_out)-1, -1)))
    faces, next_dart, rotations = graph_face_count(edge_words, signs_out)
    expected_faces = len(signs_out) + 4
    planar = len(faces) == expected_faces
    base_after_deleting_shortcut = [x for x in zero if abs(x) <= n]
    assert base_after_deleting_shortcut == visits
    assert signs_out[:n] == signs
    # Re-audit the original diagram and exact chosen exterior after erasure.
    audit_record(visits, signs, exterior)
    exterior_after_erasure, merged_face_components = erased_exterior_boundary(
        edge_words, faces, rotations, exterior, n)
    relations = relation_data(edge_words, signs_out)
    return {
        "label": label, "order_choices": order_choices,
        "events": events, "edge_words": edge_words,
        "crossing_signs": "".join(signs_out),
        "crossings": len(signs_out), "faces": len(faces),
        "expected_planar_faces": expected_faces, "planar_rotation_system": planar,
        "original_code_and_exterior_recover_after_auxiliary_erasure": True,
        "exterior_arc_boundary_after_face_union": exterior_after_erasure,
        "chosen_exterior_preserved_after_erasure": exterior_after_erasure == sorted(exterior),
        "merged_components_after_auxiliary_erasure": merged_face_components,
        "wirtinger_presentation_candidate": relations,
    }


def extract_row(label, code):
    visits, signs, exterior = code_parts(code)
    geom = dual_tree_paths(visits, signs, exterior)
    events = path_events(visits, signs, geom)
    repeated = {arc: [ev["event"] for ev in events if ev["arc"] == arc]
                for arc in sorted({ev["arc"] for ev in events})}
    repeated = {arc: evs for arc, evs in repeated.items() if len(evs) > 1}
    choices = []
    keys = list(repeated)
    for flips in itertools.product((False, True), repeat=len(keys)):
        order = {}
        for arc, flip in zip(keys, flips):
            ids = repeated[arc]
            order[str(arc)] = ids[::-1] if flip else ids[:]
        choices.append(order)
    base_order = {str(arc): [ev["event"] for ev in events if ev["arc"] == arc]
                  for arc in sorted({ev["arc"] for ev in events}) if arc not in repeated}
    candidates = []
    for choice in choices:
        order = dict(base_order)
        order.update(choice)
        candidates.append(build_candidate(label, visits, signs, exterior, events, order))
    return {
        "label": label, "source_code": code, "exterior": exterior,
        "tail_face": geom["tail_face"], "head_face": geom["head_face"],
        "exterior_face": geom["exterior_face"],
        "tail_to_exterior_arcs": geom["tail_to_exterior"],
        "head_to_exterior_arcs": geom["head_to_exterior"],
        "through_exterior_arc_sequence": [ev["arc"] for ev in events],
        "events": events, "repeated_arc_orders_enumerated": len(candidates),
        "planar_candidates": [c for c in candidates if c["planar_rotation_system"]],
        "nonplanar_candidates": [c for c in candidates if not c["planar_rotation_system"]],
        "candidates": candidates,
    }


def main():
    rows = {}
    for line in RESIDUALS.read_text().splitlines():
        row = json.loads(line)
        if row["id"] in {"4_86", "5_99"}:
            rows[row["id"]] = row["source_code"]
    assert set(rows) == {"4_86", "5_99"}
    out = {
        "status": "exploratory extraction only; no representation counts or equivalence claims",
        "vertex_rotation_convention": {
            "tail_ccw": ["zero_out", "plus_tail_out", "minus_tail_out"],
            "head_ccw": ["zero_in", "minus_head_in", "plus_head_in"],
            "infinity_ccw": ["plus_tail_in", "plus_head_out", "minus_head_out", "minus_tail_in"],
            "infinity_relation": "minus_tail * plus_tail * plus_head^-1 * minus_head^-1 = 1",
            "tail_relation": "zero * minus_tail * plus_tail = 1",
            "head_relation": "zero^-1 * plus_head^-1 * minus_head^-1 = 1",
        },
        "trivial_zero_crossing_control": extract_row("trivial_zero", "||0"),
        "rows": {k: extract_row(k, rows[k]) for k in ("4_86", "5_99")},
    }
    (WORK / "hgraph_extraction_pilot.json").write_text(json.dumps(out, indent=2) + "\n")
    for key, row in out["rows"].items():
        print(key, "dual routes", row["tail_to_exterior_arcs"], row["head_to_exterior_arcs"],
              "shortcut passages", len(row["events"]), "planar orderings",
              row["repeated_arc_orders_enumerated"], "genus-zero survivors", len(row["planar_candidates"]),
              "exterior-preserving candidates",
              sum(c["chosen_exterior_preserved_after_erasure"] for c in row["candidates"]))
    ctl = out["trivial_zero_crossing_control"]["planar_candidates"]
    print("trivial zero control planar candidates", len(ctl))
    assert len(ctl) == 1 and ctl[0]["planar_rotation_system"]


if __name__ == "__main__":
    main()

