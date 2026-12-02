#!/usr/bin/env python3
"""Independent code, geometry, presentation, Tietze, and serialization audit."""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIT7 = HERE.parent
PACKAGE = BIT7.parents[1]
CATALOGUE = PACKAGE / "inputs" / "planar-through-5.json"
CASES = BIT7 / "cases36.json"
ARCHIVE = BIT7 / "full_recompute" / "inputs"
EDGES = ("zero", "plus_tail", "plus_head", "minus_tail", "minus_head")

def parse_code(text: str):
    visits, signs, exterior = text.strip().split("|")
    visit_values = tuple(int(x) for x in re.split(r"[,\s]+", visits.strip()) if x)
    exterior_values = tuple(sorted(set(int(x) for x in re.split(r"[,\s]+", exterior.strip()) if x)))
    return visit_values, signs.strip(), exterior_values

def render_code(code):
    v, s, e = code
    return ",".join(map(str, v)) + "|" + s + "|" + ",".join(map(str, e))

def revrot(code):
    visits, signs, exterior = code
    labels, out, new_signs = {}, [], []
    for visit in reversed(visits):
        visit = -visit
        old = abs(visit)
        if old not in labels:
            labels[old] = len(labels) + 1
            new_signs.append(signs[old - 1])
        out.append(labels[old] if visit > 0 else -labels[old])
    return tuple(out), "".join(new_signs), tuple(sorted(2 * len(signs) - e for e in exterior))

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

def inv(word):
    return [-x for x in reversed(word)]

def reduce_word(word):
    result = []
    for letter in word:
        if result and result[-1] == -letter:
            result.pop()
        else:
            result.append(letter)
    return result

def cyclic_reduce(word):
    result = reduce_word(word)
    while len(result) > 1 and result[0] == -result[-1]:
        result = result[1:-1]
    return result

def substitute(word, images):
    result = []
    for letter in word:
        if abs(letter) not in images:
            result.append(letter)
        else:
            piece = images[abs(letter)]
            result.extend(piece if letter > 0 else inv(piece))
    return reduce_word(result)

def audit_tietze(generator_ids, original_relators, initial_peripherals, recorded):
    relators = [cyclic_reduce(r) for r in original_relators]
    relators = [r for r in relators if r]
    images = {g: [g] for g in generator_ids}
    generators = list(generator_ids)
    peripherals = {k: [list(w) for w in ws] for k, ws in initial_peripherals.items()}
    trace = recorded["tietze_trace"]
    for step_no, step in enumerate(trace):
        choice = None
        for ri, relator in enumerate(relators):
            counts = Counter(abs(x) for x in relator)
            hit = next((g for g, n in counts.items() if n == 1), None)
            if hit is not None:
                pos = next(i for i, x in enumerate(relator) if abs(x) == hit)
                choice = (ri, hit, pos)
                break
        if choice is None:
            raise ValueError(f"unexpected Tietze step {step_no}: no eliminable generator")
        ri, generator, position = choice
        relator = relators.pop(ri)
        pivot = relator[position]
        remainder = reduce_word(relator[position + 1:] + relator[:position])
        solved = inv(remainder) if pivot > 0 else remainder
        if step["eliminated"] != generator or step["from_relator"] != relator or step["solved_word"] != solved:
            raise ValueError(f"Tietze trace step {step_no} does not follow the relator")
        replacement = {generator: solved}
        for old in images:
            images[old] = substitute(images[old], replacement)
        images[generator] = reduce_word(solved)
        relators = [cyclic_reduce(substitute(r, replacement)) for r in relators]
        relators = [r for r in relators if r]
        peripherals = {k: [substitute(w, replacement) for w in ws]
                       for k, ws in peripherals.items()}
        generators.remove(generator)
    if generators != recorded["reduced_generators"]:
        raise ValueError("reduced generator IDs differ from audited Tietze elimination")
    if relators != recorded["reduced_relators"]:
        raise ValueError("reduced relators differ from audited Tietze elimination")
    if images != {int(k): v for k, v in recorded["reconstruction_words"].items()}:
        raise ValueError("original-generator reconstruction differs from audited elimination")
    if peripherals != recorded["peripheral_reconstruction_words"]:
        raise ValueError("peripheral reconstruction differs from audited elimination")
    return {"elimination_steps": len(trace), "remaining_generators": len(generators),
            "reduced_relator_count": len(relators),
            "all_elimination_steps_and_reconstruction_words_verified": True}

def parse_serialized(path):
    data = {"OR": [], "RR": [], "IM": {}, "PTAIL": {}, "PHEAD": {}}
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if fields[0] == "CASE": data["CASE"] = fields[1]
        elif fields[0] == "META": data["META"] = list(map(int, fields[1:]))
        elif fields[0] == "SOURCE": data["SOURCE"] = fields[1]
        elif fields[0] == "ORIG_IDS": data["ORIG_IDS"] = list(map(int, fields[1].split()))
        elif fields[0] == "FREE_IDS": data["FREE_IDS"] = list(map(int, fields[1].split()))
        elif fields[0] == "EDGE_START": data["EDGE_START"] = list(map(int, fields[1].split()))
        elif fields[0] in ("OR", "RR"):
            word = [] if fields[2] == "-" else list(map(int, fields[2].split()))
            if len(word) != int(fields[1]): raise ValueError("serialized word length mismatch")
            data[fields[0]].append(word)
        elif fields[0] == "IM":
            word = [] if fields[3] == "-" else list(map(int, fields[3].split()))
            if len(word) != int(fields[2]): raise ValueError("serialized reconstruction length mismatch")
            data["IM"][int(fields[1])] = word
        elif fields[0] in ("PTAIL", "PHEAD"):
            word = [] if fields[3] == "-" else list(map(int, fields[3].split()))
            if len(word) != int(fields[2]): raise ValueError("serialized peripheral length mismatch")
            data[fields[0]][int(fields[1])] = word
    return data

def expected_serialized_semantics(label, code, presentation, generator_names):
    orig = presentation["generator_names"]
    free = presentation["reduced_generators"]
    orig_idx, free_idx = {g: i for i, g in enumerate(orig)}, {g: i for i, g in enumerate(free)}
    def remap(word, lookup):
        return [((1 if x > 0 else -1) * (lookup[abs(x)] + 1)) for x in word]
    return {
        "CASE": label,
        "META": [len(orig), len(free), len(presentation["original_relators"]), len(presentation["reduced_relators"])],
        "SOURCE": render_code(code),
        "ORIG_IDS": orig,
        "FREE_IDS": free,
        "EDGE_START": [orig_idx[presentation["edge_start_generator_ids"][e]] for e in EDGES],
        "OR": [remap(w, orig_idx) for w in presentation["original_relators"]],
        "RR": [remap(w, free_idx) for w in presentation["reduced_relators"]],
        "IM": {i: remap(presentation["reconstruction_words"][str(g)], free_idx) for i, g in enumerate(orig)},
        "PTAIL": {i: remap(w, free_idx) for i, w in enumerate(presentation["peripheral_reconstruction_words"]["tail"])},
        "PHEAD": {i: remap(w, free_idx) for i, w in enumerate(presentation["peripheral_reconstruction_words"]["head"])},
    }

def audit_output(output_dir: Path):
    manifest = json.loads((output_dir / "rebuild_manifest.json").read_text())
    catalog = json.loads(CATALOGUE.read_text())
    cases = json.loads(CASES.read_text())["cases"]
    catalog_rows = {r["id"]: r for r in catalog["records"] if r.get("space") == "planar"}
    case_rows = {r["id"]: r for r in cases}
    if len(manifest["records"]) != 72:
        raise ValueError("expected 72 rebuilt presentation records")
    check_counts = Counter()
    alternate_check_counts = Counter()
    errors = []
    for record in manifest["records"]:
        ident, kind, label = record["id"], record["kind"], record["label"]
        raw_catalog = catalog_rows[ident]["gauss"]
        catalog_code = (tuple(raw_catalog["visits"]), raw_catalog["signs"], tuple(sorted(raw_catalog["exterior"])))
        source = parse_code(case_rows[ident]["source_code"])
        code = parse_code(record["code"])
        expected_code = source if kind == "source" else revrot(source)
        checks = {}
        checks["catalogue_and_case_source_bind"] = catalog_code == source
        checks["generated_code_has_exact_source_or_revrot_target"] = code == expected_code
        checks["target_matches_pinned_bit7_code"] = (kind == "source" or render_code(code) == case_rows[ident]["target_code"])
        routes = source_routes(code)
        embedding = record["embedding"]
        saved_routes = embedding["dual_paths"]
        checks["independent_dual_route_reconstruction"] = (
            routes["tail_to_exterior"] == saved_routes["tail_to_exterior"] and
            routes["head_to_exterior"] == saved_routes["head_to_exterior"] and
            [e["arc"] for e in routes["events"]] == saved_routes["through_arcs"])
        rebuilt_edges, rebuilt_words, rebuilt_signs, lane_order = rebuild_edge_words(code, embedding)
        checks["independent_event_to_edgeword_rebuild"] = (rebuilt_words == embedding["edge_words"] and rebuilt_signs == embedding["signs"])
        checks["original_planar_rotation_and_unique_exterior"] = routes["face_count"] == len(code[1]) + 1
        geometry = audit_hgraph_geometry(rebuilt_words, rebuilt_signs, code[2], len(code[1]),
                                         embedding["tail_reversed"], embedding["head_reversed"],
                                         embedding["infinity_order_indices"])
        checks["independent_genus_zero_and_exterior_audit"] = (
            geometry["genus_zero"] and geometry["exterior_matches_source"] and
            geometry["face_count"] == embedding["faces"])
        gen_names, original_relators = independent_relators(rebuilt_words, rebuilt_signs)
        original_ids = sorted({g for values in gen_names.values() for g in values})
        presentation = record["presentation"]
        checks["independent_full_wirtinger_and_vertex_relators"] = (
            original_ids == presentation["generator_names"] and
            original_relators == presentation["original_relators"])
        checks["independent_generator_interval_assignment"] = (
            gen_names == presentation["edge_generator_names"])
        audit_tietze(original_ids, original_relators,
                     {"tail": [[gen_names["zero"][0]], [gen_names["minus_tail"][0]], [gen_names["plus_tail"][0]]],
                      "head": [[gen_names["zero"][-1]], [gen_names["plus_head"][-1]], [gen_names["minus_head"][-1]]]},
                     presentation)
        checks["independent_tietze_and_reconstruction"] = True
        input_path = output_dir / record["generated_input"]
        serialized = parse_serialized(input_path)
        expected = expected_serialized_semantics(label, code, presentation, gen_names)
        checks["serialized_semantics_match_independent_presentation"] = all(serialized.get(k) == v for k, v in expected.items())
        archive_path = ARCHIVE / record["generated_input"]
        checks["generated_input_byte_exact_to_archived_prepared_input"] = input_path.read_bytes() == archive_path.read_bytes()
        failed = [name for name, passed in checks.items() if not passed]
        for name in checks:
            check_counts[name] += 1
        if failed:
            errors.append({"id": ident, "kind": kind, "failed_checks": failed})
        record["independent_geometry"] = geometry
        record["independent_route_event_count"] = len(routes["events"])
        record["independent_serialized_word_counts"] = {
            "original_relators": len(original_relators),
            "reduced_relators": len(presentation["reduced_relators"]),
            "initial_generators": len(original_ids),
            "free_generators": len(presentation["reduced_generators"]),
        }
        record["independent_checks"] = checks
    alternate_records = manifest.get("alternate_target_presentations", [])
    by_id = {r["id"]: r for r in manifest["records"] if r["kind"] == "target"}
    for record in alternate_records:
        ident = record["id"]
        base_record = by_id[ident]
        code = parse_code(record["code"])
        embedding = base_record["embedding"]
        alternative = record["presentation"]
        edge_words = embedding["edge_words"]
        signs = embedding["signs"]
        gen_names, original_relators = independent_relators(edge_words, signs)
        original_ids = sorted({g for values in gen_names.values() for g in values})
        checks = {}
        checks["alternative_code_matches_verified_target"] = code == parse_code(base_record["code"])
        checks["alternative_keeps_independent_original_relators"] = (
            original_ids == alternative["generator_names"]
            and original_relators == alternative["original_relators"]
            and alternative["original_relators"] == base_record["presentation"]["original_relators"])
        checks["alternative_order_is_a_permutation_of_original_relators"] = (
            Counter(tuple(w) for w in alternative["tietze_ordered_relators"])
            == Counter(tuple(w) for w in original_relators))
        checks["alternative_reduces_to_rank_four"] = len(alternative["reduced_generators"]) == 4
        audit_tietze(original_ids, alternative["tietze_ordered_relators"],
                     {"tail": [[gen_names["zero"][0]], [gen_names["minus_tail"][0]],
                               [gen_names["plus_tail"][0]]],
                      "head": [[gen_names["zero"][-1]], [gen_names["plus_head"][-1]],
                               [gen_names["minus_head"][-1]]]}, alternative)
        checks["independent_alternate_tietze_and_reconstruction"] = True
        path = output_dir / record["generated_input"]
        serialized = parse_serialized(path)
        expected = expected_serialized_semantics(record["label"], code, alternative, gen_names)
        checks["alternate_serialization_matches_independent_presentation"] = all(
            serialized.get(k) == v for k, v in expected.items())
        primary_path = output_dir / base_record["generated_input"]
        primary_or = [line for line in primary_path.read_text().splitlines() if line.startswith("OR\t")]
        alternate_or = [line for line in path.read_text().splitlines() if line.startswith("OR\t")]
        checks["alternate_preserves_all_original_relator_rows"] = primary_or == alternate_or
        for name in checks:
            alternate_check_counts[name] += 1
        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            errors.append({"id": ident, "kind": "alternate_target", "failed_checks": failed})
        record["independent_checks"] = checks
    return {"schema": "independent-hcurve-construction-audit-v1",
            "status": "verified" if (not errors and all(n == 72 for n in check_counts.values())
                                       and all(n == len(alternate_records) for n in alternate_check_counts.values())) else "failed",
            "presentation_count": len(manifest["records"]),
            "alternate_target_count": len(alternate_records), "error_count": len(errors),
            "check_counts": dict(check_counts), "alternate_check_counts": dict(alternate_check_counts),
            "errors": errors,
            "method": "Independent signed-Gauss face rotation and dual BFS; independently rebuilt route events, edge insertion words, crossing signs, H-graph vertex/crossing rotations, ribbon faces, erased-exterior DSU, Wirtinger/vertex relators, safe-Tietze trace, reconstructed original relators, and serialized input semantics. Exact input bytes are also compared with the preserved 72 prepared files."}

if __name__ == "__main__":
    raise SystemExit("Run rebuild_inputs.py --output-dir PATH; it invokes this independent audit.")
