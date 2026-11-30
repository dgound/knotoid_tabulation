#!/usr/bin/env python3
"""Replay the compact forest paths supporting the primeness baseline.

This verifier deliberately does not build all 823,905 diagram objects. It
streams the pinned generator and forest, stores the forest as integer arrays,
and constructs diagram objects only for edges used by the named proof paths.
Run after fixture extraction, verified seed replay, and independent
divisibility verification.
"""
from array import array
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import resource
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]
sys.path.insert(0, str(PACKAGE / "vendor"))

from tools.gauss_rules.verify import _r1_rewrites, _r2_rewrites, _r3_rewrites
from tools.knotoid_plot.model import Diagram
from tools.lower_crossing.polynomials import GaussDiagram, involution_images, parse_polynomial

N = 823_905
EXPECTED_GENERATOR_ROWS = 823_904
EXPECTED_FOREST_EDGES = 821_988
EXPECTED_COMPONENTS = 1_917
EXPECTED_GENERATOR_SHA256 = "5e1501f6f2a8df2f7b78dad62e7ccd97fd273a56dcc4a3efaa95764c4b22aa6c"
EXPECTED_FOREST_SHA256 = "1249cb241c3bdf0440cc25ea171ee24ca7206a0ac324999071322784089c2efc"
U32_NONE = 0xFFFFFFFF
MOVE_FUNCS = {"R1": _r1_rewrites, "R2": _r2_rewrites, "R3": _r3_rewrites}


def path(rel):
    return HERE / rel


def digest_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def require_limits():
    assert sys.platform.startswith("linux"), "run in the bounded Linux verifier"
    limits = {}
    for name, cap in (("RLIMIT_AS", 256 * 1024**2), ("RLIMIT_CPU", 120)):
        soft, hard = resource.getrlimit(getattr(resource, name))
        assert 0 < soft <= cap and 0 < hard <= cap, (name, soft, hard, cap)
        limits[name] = {"soft": soft, "hard": hard}
    return limits


def code_key(fields):
    word = fields.get("gauss_code", fields.get("word", ""))
    signs = fields.get("crossing_signs", fields.get("signs", ()))
    exterior = fields.get("exterior_arcs", fields.get("exterior", ()))
    if isinstance(word, str):
        word = word.split()
    if isinstance(signs, str):
        signs = list(signs)
    if isinstance(exterior, str):
        exterior = exterior.split()
    sign_values = tuple(1 if s in ("+", 1) else -1 for s in signs)
    return (tuple(map(int, word)), sign_values,
            tuple(sorted(map(int, exterior))))


def parse_code_line(raw):
    g, signs, exterior = raw.decode("ascii").rstrip("\n").split("\t")
    return (tuple(map(int, g.split())),
            tuple(1 if x == "+" else -1 for x in signs),
            tuple(sorted(map(int, exterior.split()))))


def key_json(key):
    return {"gauss_code": list(key[0]), "crossing_signs": list(key[1]),
            "exterior_arcs": list(key[2])}


def read_labels(wanted_ids, tree_component, selected_tree_components, crossing_count):
    labels = {}
    component_to_tree = {}
    tree_to_component = {}
    crossing_counts = Counter()
    zero_component = None
    p = path("component_labels.tsv")
    with p.open(newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for expected_id, row in enumerate(reader):
            rid = int(row["source_row_id"])
            assert rid == expected_id
            component = int(row["component_id"])
            tree_cid = tree_component[rid]
            prior = component_to_tree.setdefault(component, tree_cid)
            assert prior == tree_cid, ("cached component split", component, rid)
            prior = tree_to_component.setdefault(tree_cid, component)
            assert prior == component, ("forest partition mismatch", tree_cid, rid)
            if rid == 0:
                zero_component = component
            if rid in wanted_ids:
                labels[rid] = {"component_id": component,
                               "composite_proved": row["composite_proved"]}
            if tree_cid in selected_tree_components:
                crossing_counts[crossing_count[rid]] += 1
    assert expected_id + 1 == N
    assert zero_component is not None
    assert len(component_to_tree) == EXPECTED_COMPONENTS
    assert len(tree_to_component) == EXPECTED_COMPONENTS
    assert labels.keys() == wanted_ids
    return labels, zero_component, crossing_counts, digest_file(p)


def root_forest(forest_path):
    global TREE_COMPONENT
    # The adjacency occupies about 24 MiB for the archived graph. All large
    # collections are fixed-width arrays, not Python edge or node objects.
    head = array("i", [-1]) * N
    neighbor, following, edge_id = array("I"), array("i"), array("I")
    forest_digest = hashlib.sha256()
    edge_count = 0
    with forest_path.open("rb") as f:
        for raw in f:
            forest_digest.update(raw)
            rec = json.loads(raw)
            a, b = int(rec["source_row_id"]), int(rec["target_row_id"])
            assert 0 <= a < N and 0 <= b < N and a != b
            eid = edge_count
            edge_count += 1
            neighbor.append(b); following.append(head[a]); edge_id.append(eid)
            head[a] = len(neighbor) - 1
            neighbor.append(a); following.append(head[b]); edge_id.append(eid)
            head[b] = len(neighbor) - 1
    assert edge_count == EXPECTED_FOREST_EDGES
    assert forest_digest.hexdigest() == EXPECTED_FOREST_SHA256

    parent = array("i", [-2]) * N
    parent_edge = array("I", [U32_NONE]) * N
    depth = array("I", [0]) * N
    TREE_COMPONENT = array("I", [U32_NONE]) * N
    stack = array("I")
    component_count = 0
    for start in range(N):
        if parent[start] != -2:
            continue
        cid = component_count
        component_count += 1
        parent[start] = -1
        TREE_COMPONENT[start] = cid
        stack.append(start)
        while stack:
            u = stack.pop()
            arc = head[u]
            while arc != -1:
                v, eid = neighbor[arc], edge_id[arc]
                if eid != parent_edge[u]:
                    if parent[v] == -2:
                        parent[v] = u
                        parent_edge[v] = eid
                        depth[v] = depth[u] + 1
                        TREE_COMPONENT[v] = cid
                        stack.append(v)
                    else:
                        raise AssertionError(("cycle in purported forest", u, v, eid))
                arc = following[arc]
    assert component_count == EXPECTED_COMPONENTS
    assert edge_count == N - component_count
    return parent, parent_edge, depth, TREE_COMPONENT, edge_count, forest_digest.hexdigest()


def make_path(source, target, parent, parent_edge, depth, tree_component):
    assert tree_component[source] == tree_component[target], (source, target)
    left_nodes, left_edges = array("I", [source]), array("I")
    right_nodes, right_edges = array("I", [target]), array("I")
    a, b = source, target
    while depth[a] > depth[b]:
        left_edges.append(parent_edge[a]); a = parent[a]; left_nodes.append(a)
    while depth[b] > depth[a]:
        right_edges.append(parent_edge[b]); b = parent[b]; right_nodes.append(b)
    while a != b:
        left_edges.append(parent_edge[a]); a = parent[a]; left_nodes.append(a)
        right_edges.append(parent_edge[b]); b = parent[b]; right_nodes.append(b)
    nodes = array("I", left_nodes)
    nodes.extend(reversed(right_nodes[:-1]))
    edges = array("I", left_edges)
    edges.extend(reversed(right_edges))
    assert len(nodes) == len(edges) + 1
    assert nodes[0] == source and nodes[-1] == target
    return nodes, edges


def replay_edge(edge, source, target):
    """Validate the archived directed edge; its inverse may be traversed."""
    kind = edge["kind"]
    if kind == "symmetry":
        transform = edge["arguments"]["transform"]
        images = {im.label: (im.diagram.crossings, im.diagram.signs,
                             tuple(sorted(im.diagram.exterior_arcs)))
                  for im in involution_images(GaussDiagram(*source))}
        assert images.get(transform) == target, ("invalid symmetry", transform)
        return
    fn = MOVE_FUNCS[kind]
    diagram = Diagram(*source)
    diagram.check_planar()
    internal = tuple(edge["arguments"]["internal_arcs"])
    assert any((rw.result.code, rw.result.signs, rw.result.exterior) == target
               and tuple(rw.internal_arcs) == internal for rw in fn(diagram)), (
                   "invalid recorded move", kind, internal, source, target)


def main():
    global CROSSING_COUNT
    started = time.monotonic()
    limits = require_limits()
    sphere_doc = json.loads(path("sphere_trivial_components.json").read_text())
    div_original = json.loads(path("invariant_products/independent_divisibility.json").read_text())
    div_verified = json.loads(path("invariant_products/verified_independent_divisibility.json").read_text())
    verified_seeds = json.loads(path("height_closure/verified_seeds.json").read_text())
    assert div_verified["verified"] is True and verified_seeds["verified"] is True

    # Re-derive the conditional 506-name set from the pinned original result
    # rows and the independently replayed seed names/components.
    seed_records = verified_seeds["seeds"]
    seed_names = {r["name"] for r in seed_records}
    assert len(seed_names) == 20 and verified_seeds["count"] == 20
    div_rows = {r["name"]: r for r in div_original["results"]}
    assert len(div_rows) == len(div_original["results"]) == 859
    seed_source_components = {int(div_rows[n]["catalog_component_id"]) for n in seed_names}
    assert sorted(seed_source_components) == sorted(div_verified["seed_source_component_ids"])
    conditional = sorted(
        r["name"] for r in div_original["results"]
        if not r["dbc_divisible_by_Q"]
        and int(r["normal_component_id"]) in seed_source_components
        and r["name"] not in seed_names
    )
    assert conditional == sorted(div_verified["names_by_criterion"]["conditional_nondivisible_nonseed_names"])
    assert len(conditional) == 506

    # Reconstruct the exact 41 endpoint catalogue references and all 712
    # tested normal rows whose saved components meet one of them.
    endpoint_rows_by_component = {}
    for row in div_original["results"]:
        catalog_code = code_key(row["catalog_exact_code"])
        if 0 in catalog_code[2] or len(catalog_code[0]) in catalog_code[2]:
            endpoint_rows_by_component.setdefault(int(row["catalog_component_id"]), []).append(row)
    assert len(endpoint_rows_by_component) == 41
    endpoint_refs_by_name = {
        row["name"]: row
        for records in endpoint_rows_by_component.values()
        for row in records
    }
    assert len(endpoint_refs_by_name) == 41
    endpoint_connections_input = []
    for row in div_original["results"]:
        component = int(row["normal_component_id"])
        if component not in endpoint_rows_by_component:
            continue
        refs = sorted(endpoint_rows_by_component[component], key=lambda x: x["name"])
        saved_names = sorted(row["endpoint_catalog_names_for_normal_component"])
        assert saved_names == [ref["name"] for ref in refs]
        endpoint_connections_input.append((row, refs))
    endpoint_connections_input.sort(key=lambda pair: pair[0]["name"])
    endpoint_candidate_names = [row["name"] for row, _ in endpoint_connections_input]
    assert len(endpoint_connections_input) == 712
    assert endpoint_candidate_names == sorted(
        div_verified["names_by_criterion"]["normal_component_matches_an_endpoint_source_component"])

    # Select the full nonzero sphere-trivial representative set, then bind
    # catalogue records to those exact source components.
    sphere_certs = sphere_doc["representative_certificates"]
    assert len(sphere_certs) == 293
    sphere_nonzero = [c for c in sphere_certs if int(c["source_row_id"]) != 0]
    assert len(sphere_nonzero) == 292
    sphere_ids = set()
    for c in sphere_nonzero:
        sphere_ids.update((int(c["source_row_id"]), int(c["normal_row_id"])))

    catalog_path = path("output/manuscript_integration_20261002/figures/plane/primes_5_crossings_plane.txt")
    catalog_rows = []
    catalog_keys = set()
    with catalog_path.open(newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            k = code_key({"gauss_code": r["gc1"], "crossing_signs": r["gc2"], "exterior_arcs": r["gc3"]})
            catalog_rows.append({"name": r["name"], "status": r["status"], "key": k})
            catalog_keys.add(k)
    assert len(catalog_rows) == 1_137

    # Identify exact certified seed rows from the independently replayed seed
    # records. The downstream path is still replayed move by move below.
    seeds_by_component = {}
    div_by_seed_name = div_rows
    seed_code_by_name = {}
    for rec in seed_records:
        name = rec["name"]
        seed_code = code_key(rec["catalog_code"])
        seed_code_by_name[name] = seed_code
        seed_row_id = int(rec["generator_row_id"])
        comp = int(div_by_seed_name[name]["catalog_component_id"])
        assert comp not in seeds_by_component
        seeds_by_component[comp] = {"name": name, "row_id": seed_row_id,
                                    "code": seed_code}

    div_requests = []
    input_ids = set(sphere_ids)
    seed_key_to_name = {v: k for k, v in seed_code_by_name.items()}
    for name in conditional:
        row = div_rows[name]
        normal_id = int(row["normal_row_id"])
        catalog_id = int(row["catalog_row_id"])
        normal_component = int(row["normal_component_id"])
        assert normal_component in seeds_by_component
        seed = seeds_by_component[normal_component]
        div_requests.append({"name": name, "normal_row_id": normal_id,
                             "catalog_row_id": catalog_id,
                             "seed_name": seed["name"], "seed_row_id": seed["row_id"],
                             "normal_component_id": normal_component})
        input_ids.update((normal_id, catalog_id, seed["row_id"]))
    assert len(div_requests) == 506
    endpoint_requests = []
    for row, refs in endpoint_connections_input:
        normal_id = int(row["normal_row_id"])
        input_ids.add(normal_id)
        for ref in refs:
            endpoint_requests.append({"candidate_name": row["name"],
                                      "normal_row_id": normal_id,
                                      "endpoint_name": ref["name"],
                                      "endpoint_row_id": int(ref["catalog_row_id"]),
                                      "normal_component_id": int(row["normal_component_id"])})
            input_ids.add(int(ref["catalog_row_id"]))
    assert len(endpoint_requests) == 712

    # Full generator scan verifies count/hash while retaining only requested
    # row codes, seed rows and the 1,137 catalogue row bindings.
    wanted_keys = catalog_keys | set(seed_key_to_name)
    rows_by_id = {0: ((), (), (0,))}
    row_by_key = {}
    CROSSING_COUNT = array("B", [0]) * N
    generator = path("output/lower_crossing_20261003/generator_5_plane.tsv")
    source_hash = hashlib.sha256()
    row_count = 0
    with generator.open("rb") as f:
        for row_id, raw in enumerate(f, 1):
            source_hash.update(raw)
            row_count = row_id
            code = parse_code_line(raw)
            assert CROSSING_COUNT[row_id] == 0
            CROSSING_COUNT[row_id] = len(code[1])
            if row_id in input_ids:
                rows_by_id[row_id] = code
            if code in wanted_keys:
                row_by_key.setdefault(code, []).append(row_id)
    assert row_count == EXPECTED_GENERATOR_ROWS
    assert source_hash.hexdigest() == EXPECTED_GENERATOR_SHA256
    assert set(input_ids) <= rows_by_id.keys()
    assert all(len(row_by_key.get(k, [])) == 1 for k in wanted_keys)
    for rec in seed_records:
        assert row_by_key[seed_code_by_name[rec["name"]]] == [int(rec["generator_row_id"])]
    catalog_row_ids = {r["name"]: row_by_key[r["key"]][0] for r in catalog_rows}
    for req in div_requests:
        src = div_rows[req["name"]]
        assert catalog_row_ids[req["name"]] == req["catalog_row_id"]
        assert rows_by_id[req["catalog_row_id"]] == code_key(src["catalog_exact_code"])
        assert rows_by_id[req["normal_row_id"]] == code_key(src["normal_exact_code"])
    for req in endpoint_requests:
        candidate = div_rows[req["candidate_name"]]
        endpoint = div_rows[req["endpoint_name"]]
        assert catalog_row_ids[req["endpoint_name"]] == req["endpoint_row_id"]
        assert rows_by_id[req["normal_row_id"]] == code_key(candidate["normal_exact_code"])
        assert rows_by_id[req["endpoint_row_id"]] == code_key(endpoint["catalog_exact_code"])
    input_ids.update(catalog_row_ids.values())

    # Hash and index the complete forest using fixed-width arrays, then root
    # every tree. This graph is only used to find candidate paths; each edge on
    # each reported path is independently replayed below.
    forest_path = path("inventory/forest_all_le5_v2.jsonl")
    parent, parent_edge, depth, tree_component, edge_count, forest_hash = root_forest(forest_path)
    assert forest_hash == EXPECTED_FOREST_SHA256

    selected_tree_components = {tree_component[int(c["source_row_id"])] for c in sphere_nonzero}
    labels, zero_label_component, diagram_counts, labels_hash = read_labels(
        input_ids, tree_component, selected_tree_components, CROSSING_COUNT)
    component_to_cert = {}
    for cert in sphere_nonzero:
        a, b, cid = (int(cert["source_row_id"]), int(cert["normal_row_id"]),
                     int(cert["component_id"]))
        assert labels[a]["component_id"] == cid
        assert labels[a]["composite_proved"] == "0"
        assert labels[b]["component_id"] == zero_label_component
        assert tree_component[a] != tree_component[b]
        assert tree_component[b] == tree_component[0]
        assert cid not in component_to_cert
        component_to_cert[cid] = cert
    for req in div_requests:
        row = div_rows[req["name"]]
        assert labels[req["normal_row_id"]]["component_id"] == req["normal_component_id"]
        assert labels[req["catalog_row_id"]]["component_id"] == int(row["catalog_component_id"])
        assert labels[req["seed_row_id"]]["component_id"] == req["normal_component_id"]
        assert tree_component[req["normal_row_id"]] == tree_component[req["seed_row_id"]]
    for req in endpoint_requests:
        row = div_rows[req["candidate_name"]]
        endpoint = div_rows[req["endpoint_name"]]
        assert labels[req["normal_row_id"]]["component_id"] == req["normal_component_id"]
        assert labels[req["endpoint_row_id"]]["component_id"] == int(endpoint["catalog_component_id"])
        assert int(endpoint["catalog_component_id"]) == req["normal_component_id"]
        assert tree_component[req["normal_row_id"]] == tree_component[req["endpoint_row_id"]]

    # Bind each exact catalogue row to its representative using its candidate
    # component label, then require an actual replayed forest path for it.
    catalog_bindings = []
    for row in catalog_rows:
        rid = catalog_row_ids[row["name"]]
        component = labels[rid]["component_id"]
        cert = component_to_cert.get(component)
        if cert is not None:
            representative = int(cert["source_row_id"])
            assert tree_component[rid] == tree_component[representative]
            catalog_bindings.append({"name": row["name"], "row_id": rid,
                                     "catalog_status": row["status"],
                                     "component_id": component,
                                     "representative_row_id": representative})
    catalog_bindings.sort(key=lambda r: r["name"])
    assert len(catalog_bindings) == 278

    # The exterior change source→normal is explicitly spherical only. The
    # planar forest paths are catalogue row→representative and normal→zero.
    path_requests = []
    for cert in sphere_nonzero:
        a, b = int(cert["source_row_id"]), int(cert["normal_row_id"])
        path_requests.append({"kind": "normal_to_spherical_trivial", "name": None,
                              "owner": a, "source": b, "target": 0})
    for binding in catalog_bindings:
        path_requests.append({"kind": "catalogue_to_representative", "name": binding["name"],
                              "source": binding["row_id"],
                              "target": binding["representative_row_id"]})
    for req in div_requests:
        path_requests.append({"kind": "normal_to_seed", "name": req["name"],
                              "source": req["normal_row_id"], "target": req["seed_row_id"]})
    for req in endpoint_requests:
        path_requests.append({"kind": "normal_to_endpoint", "candidate_name": req["candidate_name"],
                              "endpoint_name": req["endpoint_name"],
                              "source": req["normal_row_id"], "target": req["endpoint_row_id"]})

    paths = []
    used_edges = bytearray(edge_count)
    needed_codes = bytearray(N)
    for rid in input_ids:
        needed_codes[rid] = 1
    path_arrays = {}
    for req in path_requests:
        pair = (req["source"], req["target"])
        if pair not in path_arrays:
            nodes, edges = make_path(req["source"], req["target"],
                                     parent, parent_edge, depth, tree_component)
            path_arrays[pair] = (nodes, edges)
            for rid in nodes:
                needed_codes[rid] = 1
            for eid in edges:
                used_edges[eid] = 1
        paths.append((req, pair))
    needed_count = sum(needed_codes)
    assert needed_count >= len(input_ids)

    # Reload precisely the path-node codes. This second streamed read keeps the
    # parsing objects bounded while making every intermediate move exact.
    needed_code_ids = {i for i, flag in enumerate(needed_codes) if flag}
    rows_by_id = {0: ((), (), (0,))}
    source_hash_2 = hashlib.sha256()
    with generator.open("rb") as f:
        for row_id, raw in enumerate(f, 1):
            source_hash_2.update(raw)
            if row_id in needed_code_ids:
                rows_by_id[row_id] = parse_code_line(raw)
    assert source_hash_2.hexdigest() == EXPECTED_GENERATOR_SHA256
    assert set(needed_code_ids) == rows_by_id.keys()
    # Every retained state, including zero-length path endpoints, is a planar
    # diagram with a uniquely identified exterior face.
    for rid in needed_code_ids:
        diagram = Diagram(*rows_by_id[rid])
        diagram.check_planar()
        _ = diagram.exterior_index

    # Read only used edge records on the second forest pass.
    used_edge_data = {}
    second_forest_hash = hashlib.sha256()
    with forest_path.open("rb") as f:
        for eid, raw in enumerate(f):
            second_forest_hash.update(raw)
            if used_edges[eid]:
                rec = json.loads(raw)
                used_edge_data[eid] = rec
    assert second_forest_hash.hexdigest() == EXPECTED_FOREST_SHA256
    assert len(used_edge_data) == sum(used_edges)

    def replay_path(req, nodes, edges):
        assert nodes[0] == req["source"] and nodes[-1] == req["target"]
        moves = []
        for i, eid in enumerate(edges):
            a, b = nodes[i], nodes[i + 1]
            rec = used_edge_data[eid]
            u, v = int(rec["source_row_id"]), int(rec["target_row_id"])
            assert {u, v} == {a, b}
            forward = (u == a and v == b)
            # Replay in the archived directed orientation even if this path
            # traverses the certified move backwards.
            replay_edge(rec, rows_by_id[u], rows_by_id[v])
            moves.append({"forest_edge_id": int(eid), "from_row_id": int(a),
                          "to_row_id": int(b), "kind": rec["kind"],
                          "arguments": rec["arguments"], "traverse_forward": forward,
                          "reverse_of_verified_move": not forward})
        return {"row_ids": list(map(int, nodes)), "moves": moves}

    sphere_paths = {}
    catalog_paths = {}
    div_paths = []
    endpoint_paths = []
    proof_paths_by_pair = {}
    replayed_move_counts = Counter()
    for req, pair in paths:
        nodes, edges = path_arrays[pair]
        proof_path = proof_paths_by_pair.get(pair)
        if proof_path is None:
            proof_path = replay_path(req, nodes, edges)
            proof_paths_by_pair[pair] = proof_path
            replayed_move_counts.update(m["kind"] for m in proof_path["moves"])
        if req["kind"] == "normal_to_spherical_trivial":
            sphere_paths.setdefault(req["owner"], {})["normal_to_zero"] = proof_path
        elif req["kind"] == "catalogue_to_representative":
            catalog_paths[req["name"]] = proof_path
        elif req["kind"] == "normal_to_seed":
            div_paths.append({"name": req["name"], "normal_row_id": req["source"],
                              "seed_row_id": req["target"], "path": proof_path})
        else:
            endpoint_paths.append({"candidate_name": req["candidate_name"],
                                   "normal_row_id": req["source"],
                                   "endpoint_name": req["endpoint_name"],
                                   "endpoint_row_id": req["target"],
                                   "path": proof_path})

    # Recheck all sphere source and normal endpoints, including their pinned
    # exact JSON keys and the stated nontrivial planar invariant premise.
    invariants = {}
    with path("sphere_trivial_reps_original_invariants.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            invariants[int(r["source_row_id"])] = r
    one, trivial_dbc = parse_polynomial("1"), parse_polynomial("v")
    sphere_records = []
    representative_crossings = Counter()
    selected_source_ids = set()
    selected_source_components = set()
    for cert in sphere_nonzero:
        a, b = int(cert["source_row_id"]), int(cert["normal_row_id"])
        source, normal = rows_by_id[a], rows_by_id[b]
        assert source == tuple(tuple(x) for x in json.loads(cert["exact_code_key"]))
        assert normal == tuple(tuple(x) for x in json.loads(cert["normal_code_key"]))
        assert source[:2] == normal[:2] and 0 in normal[2]
        assert tree_component[a] != tree_component[b]
        assert tree_component[b] == tree_component[0]
        inv = invariants[a]
        assert code_key(inv) == source and not inv["error"]
        nontrivial = (parse_polynomial(inv["loop_arrow_polynomial"]) != one or
                      parse_polynomial(inv["dbc_jones"]) != trivial_dbc)
        assert nontrivial
        assert sphere_paths[a]["normal_to_zero"]["row_ids"][0] == b
        assert sphere_paths[a]["normal_to_zero"]["row_ids"][-1] == 0
        selected_source_ids.add(a)
        selected_source_components.add(tree_component[a])
        representative_crossings[len(source[1])] += 1
        bindings = [r for r in catalog_bindings
                    if r["representative_row_id"] == a]
        sphere_records.append({
            "component_id_from_source_record": int(cert["component_id"]),
            "source_row_id": a, "normal_row_id": b,
            "source_code": key_json(source), "normal_code": key_json(normal),
            "spherical_exterior_change": {
                "from": key_json(source), "to": key_json(normal),
                "same_signed_word_and_signs": True,
                "planar_move_claimed": False,
            },
            "source_planar_invariant_nontrivial": True,
            "normal_to_zero": sphere_paths[a]["normal_to_zero"],
            "catalogue_bindings": [
                {"name": item["name"], "row_id": item["row_id"],
                 "catalog_status": item["catalog_status"],
                 "path_to_representative": catalog_paths[item["name"]]}
                for item in bindings
            ],
        })
    assert len(sphere_records) == 292

    # Every catalogue binding has a separately replayed path to its selected
    # representative. Bind exact raw code rows after the second generator read.
    catalog_matches = []
    for binding in catalog_bindings:
        assert binding["name"] in catalog_paths
        assert rows_by_id[binding["row_id"]] == next(
            r["key"] for r in catalog_rows if r["name"] == binding["name"])
        assert catalog_paths[binding["name"]]["row_ids"][0] == binding["row_id"]
        assert catalog_paths[binding["name"]]["row_ids"][-1] == binding["representative_row_id"]
        catalog_matches.append({"name": binding["name"], "row_id": binding["row_id"],
                                "catalog_status": binding["catalog_status"]})
    assert len(catalog_matches) == 278

    # Reconfirm seed and conditional exact endpoints, then serialize every
    # replayed named path (including edge arguments and traversal directions).
    seed_connections = []
    for seed in seed_records:
        name = seed["name"]
        code = seed_code_by_name[name]
        rid = int(seed["generator_row_id"])
        assert code in row_by_key and row_by_key[code] == [rid]
        seed_connections.append({"name": name, "generator_row_id": rid,
                                 "catalog_code": key_json(code)})
    seed_connections.sort(key=lambda r: r["name"])
    assert len(seed_connections) == 20

    for req, path_record in zip(div_requests, div_paths):
        assert req["name"] == path_record["name"]
        assert tree_component[req["normal_row_id"]] == tree_component[req["seed_row_id"]]
        assert labels[req["normal_row_id"]]["component_id"] == req["normal_component_id"]
        assert labels[req["seed_row_id"]]["component_id"] == req["normal_component_id"]
        original = div_rows[req["name"]]
        assert rows_by_id[req["normal_row_id"]] == code_key(original["normal_exact_code"])
        assert rows_by_id[req["catalog_row_id"]] == code_key(original["catalog_exact_code"])
        seed_code = seed_code_by_name[req["seed_name"]]
        assert rows_by_id[req["seed_row_id"]] == seed_code
    assert len(div_paths) == 506

    endpoint_paths_by_pair = {}
    for req, path_record in zip(endpoint_requests, endpoint_paths):
        assert req["candidate_name"] == path_record["candidate_name"]
        assert req["endpoint_name"] == path_record["endpoint_name"]
        assert req["normal_row_id"] == path_record["normal_row_id"]
        assert req["endpoint_row_id"] == path_record["endpoint_row_id"]
        candidate = div_rows[req["candidate_name"]]
        endpoint = endpoint_refs_by_name[req["endpoint_name"]]
        assert rows_by_id[req["normal_row_id"]] == code_key(candidate["normal_exact_code"])
        assert rows_by_id[req["endpoint_row_id"]] == code_key(endpoint["catalog_exact_code"])
        assert path_record["path"]["row_ids"][0] == req["normal_row_id"]
        assert path_record["path"]["row_ids"][-1] == req["endpoint_row_id"]
        endpoint_paths_by_pair[(req["candidate_name"], req["endpoint_name"])] = path_record["path"]
    assert len(endpoint_paths) == len(endpoint_requests) and len(endpoint_paths) >= 712

    endpoint_connection_records = []
    for candidate, refs in endpoint_connections_input:
        references = []
        for endpoint in refs:
            name = endpoint["name"]
            reference = endpoint_paths_by_pair[(candidate["name"], name)]
            references.append({"name": name,
                               "catalog_row_id": int(endpoint["catalog_row_id"]),
                               "catalog_code": key_json(code_key(endpoint["catalog_exact_code"])),
                               "path": reference})
        endpoint_connection_records.append({
            "name": candidate["name"],
            "normal_row_id": int(candidate["normal_row_id"]),
            "normal_code": key_json(code_key(candidate["normal_exact_code"])),
            "endpoint_references": references,
        })
    assert len(endpoint_connection_records) == 712
    assert {r["name"] for r in endpoint_connection_records} == set(endpoint_candidate_names)
    used_endpoint_names = {ep["name"] for r in endpoint_connection_records
                           for ep in r["endpoint_references"]}
    assert used_endpoint_names <= set(endpoint_refs_by_name)
    assert len(used_endpoint_names) == 31
    endpoint_catalog_references = []
    for name, ref in sorted(endpoint_refs_by_name.items()):
        rid = int(ref["catalog_row_id"])
        assert catalog_row_ids[name] == rid
        assert rows_by_id[rid] == code_key(ref["catalog_exact_code"])
        assert labels[rid]["component_id"] == int(ref["catalog_component_id"])
        endpoint_catalog_references.append({
            "name": name, "catalog_row_id": rid,
            "catalog_code": key_json(code_key(ref["catalog_exact_code"])),
            "component_id": int(ref["catalog_component_id"]),
        })
    assert len(endpoint_catalog_references) == 41

    covered_names = sorted({r["name"] for r in catalog_matches} |
                           set(conditional) | seed_names)
    result = {
        "schema": "verified-planar-primality-baseline-v1",
        "verified": True,
        "claim_scope": "Exact saved catalogue bindings, nontrivial planar-invariant inputs, and replayed positive forest paths only; no new negative primeness claim.",
        "resource_limits": limits,
        "input_sha256": {
            "generator": EXPECTED_GENERATOR_SHA256,
            "forest": EXPECTED_FOREST_SHA256,
            "sphere_components": digest_file(path("sphere_trivial_components.json")),
            "original_invariants": digest_file(path("sphere_trivial_reps_original_invariants.jsonl")),
            "catalog": digest_file(catalog_path),
            "component_labels": labels_hash,
            "independent_divisibility": digest_file(path("invariant_products/independent_divisibility.json")),
            "verified_independent_divisibility": digest_file(path("invariant_products/verified_independent_divisibility.json")),
            "verified_seeds": digest_file(path("height_closure/verified_seeds.json")),
        },
        "graph": {"vertices_including_zero": N, "forest_edges": edge_count,
                  "connected_components": EXPECTED_COMPONENTS,
                  "used_forest_edges": sum(used_edges),
                  "used_path_nodes": needed_count,
                  "used_moves_by_kind": dict(sorted(replayed_move_counts.items()))},
        "sphere_trivial": {
            "verified_nonzero_representative_components": len(sphere_records),
            "by_representative_crossing_number": dict(sorted(representative_crossings.items())),
            "raw_diagrams_in_these_components": sum(diagram_counts.values()),
            "catalog_entries_covered": len(catalog_matches),
            "catalog_matches": catalog_matches,
            "named_sources": sphere_records,
            "criterion": "a nontrivial prescribed planar invariant together with the exact exterior change to an arc-0 normal diagram and a replayed planar forest path from that normal diagram to the crossing-free row establishes spherical triviality; this implies indecomposability under the stated admissible planar head-tail product convention",
            "distinct_isotopy_classes_asserted": False,
        },
        "seed_connections": {
            "verified_seed_count": len(seed_connections),
            "seeds": seed_connections,
            "conditional_nondivisible_nonseed_count": len(div_paths),
            "conditional_nondivisible_nonseed_names": conditional,
            "normal_to_exact_seed_paths": div_paths,
            "interpretation": "Each named normal diagram is explicitly connected in the forest to the exact catalogue diagram of a separately verified spherical-prime seed; this connection alone is not a proof that the candidate is prime.",
        },
        "endpoint_connections": {
            "verified": True,
            "candidate_count": len(endpoint_connection_records),
            "endpoint_reference_count": len(endpoint_catalog_references),
            "used_endpoint_reference_count": len(used_endpoint_names),
            "reference_path_count": len(endpoint_paths),
            "endpoint_catalog_references": endpoint_catalog_references,
            "connections": endpoint_connection_records,
            "interpretation": "Every saved normal-component endpoint match is bound to each exact endpoint-catalogue code named by the input and connected to it by replayed forest moves. These endpoint references are not all asserted prime by this stage.",
        },
        "covered_names": covered_names,
        "failures": 0,
        "elapsed_s": round(time.monotonic() - started, 1),
    }
    (HERE / "verified_baseline.json").write_text(json.dumps(result, indent=2) + "\n")

    # Compatibility output consumed by existing audit stages. The old summary
    # shape is retained, but its evidence is freshly path-replayed here.
    compatibility = {
        "prime_certified_components_under_admissible_planar_product_convention": len(sphere_records),
        "by_representative_crossing_number": dict(sorted(representative_crossings.items())),
        "raw_diagrams_in_these_components": sum(diagram_counts.values()),
        "catalog_entries_covered": len(catalog_matches),
        "catalog_matches": catalog_matches,
        "distinct_isotopy_classes_asserted": False,
        "criterion": result["sphere_trivial"]["criterion"],
        "failures": 0,
    }
    (HERE / "verified_sphere_trivial.json").write_text(json.dumps(compatibility, indent=2) + "\n")
    print(json.dumps({"verified_baseline": True,
                      "sphere_trivial_representatives": len(sphere_records),
                      "sphere_trivial_catalog_entries": len(catalog_matches),
                      "verified_seed_connections": len(seed_connections),
                      "conditional_nondivisible_seed_connections": len(div_paths),
                      "used_forest_edges": sum(used_edges),
                      "elapsed_s": result["elapsed_s"]}, indent=2), flush=True)


if __name__ == "__main__":
    main()
