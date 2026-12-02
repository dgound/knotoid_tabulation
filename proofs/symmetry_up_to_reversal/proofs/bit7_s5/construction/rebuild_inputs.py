#!/usr/bin/env python3
"""Rebuild all source and reverse-rotation H-graph presentations from the catalogue."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from collections import defaultdict

import hgraph_embed
import hgraph_extraction_pilot as hgraph
from alternate_tietze import choose_low_rank_presentation
from tietze import safe_tietze

HERE = Path(__file__).resolve().parent
BIT7 = HERE.parent
PACKAGE = BIT7.parents[1]
CATALOGUE = PACKAGE / "inputs" / "planar-through-5.json"
CASES = BIT7 / "cases36.json"
ARCHIVE = BIT7 / "full_recompute" / "inputs"
TARGET_PROFILE_AUDIT = BIT7 / "root_checks" / "target_profile_transform_audit.json"
EDGES = tuple(hgraph.EDGES)

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def parse_code(text: str):
    visits, signs, exterior = text.strip().split("|")
    visit_values = tuple(int(x) for x in re.split(r"[,\s]+", visits.strip()) if x)
    exterior_values = tuple(sorted(set(int(x) for x in re.split(r"[,\s]+", exterior.strip()) if x)))
    return visit_values, signs.strip(), exterior_values

def format_code(code) -> str:
    visits, signs, exterior = code
    return ",".join(map(str, visits)) + "|" + signs + "|" + ",".join(map(str, exterior))

def reverse_rotation(code):
    visits, signs, exterior = code
    mapping, out_visits, out_signs = {}, [], []
    for old in reversed(visits):
        old = -old
        crossing = abs(old)
        if crossing not in mapping:
            mapping[crossing] = len(mapping) + 1
            out_signs.append(signs[crossing - 1])
        out_visits.append(mapping[crossing] if old > 0 else -mapping[crossing])
    n = len(signs)
    return tuple(out_visits), "".join(out_signs), tuple(sorted(2 * n - arc for arc in exterior))

def free_generator_data(embedding):
    edge_words = embedding["edge_words"]
    signs = list(embedding["signs"])
    data = hgraph.relation_data(edge_words, signs)
    original_generators = sorted({g for ids in data["generator_names"].values() for g in ids})
    original_relators = [r["word"][:] for r in data["crossing_relators"]]
    original_relators += [data["tail_vertex_relator"][:], data["head_vertex_relator"][:],
                          data["infinity_vertex_relator"][:]]
    edge_starts = {edge: data["generator_names"][edge][0] for edge in EDGES}
    edge_ends = {edge: data["generator_names"][edge][-1] for edge in EDGES}
    peripherals = {
        "tail": [[edge_starts["zero"]], [edge_starts["minus_tail"]], [edge_starts["plus_tail"]]],
        "head": [[edge_ends["zero"]], [edge_ends["plus_head"]], [edge_ends["minus_head"]]],
    }
    free, reduced, peripheral_after, images, trace = safe_tietze(
        original_generators, original_relators, peripherals)
    return {
        "generator_names": original_generators,
        "edge_generator_names": data["generator_names"],
        "original_relators": original_relators,
        "reduced_generators": free,
        "reduced_relators": reduced,
        "reconstruction_words": {str(g): images[g] for g in original_generators},
        "peripheral_reconstruction_words": peripheral_after,
        "tietze_trace": trace,
        "edge_start_generator_ids": edge_starts,
        "edge_end_generator_ids": edge_ends,
    }

def word_text(word):
    return " ".join(str(int(x)) for x in word) if word else "-"

def serialize_input(label, code_text, embedding, presentation) -> str:
    generators = presentation["generator_names"]
    free = presentation["reduced_generators"]
    orig_idx = {g: i for i, g in enumerate(generators)}
    free_idx = {g: i for i, g in enumerate(free)}
    def remap(word, lookup):
        return [((1 if x > 0 else -1) * (lookup[abs(x)] + 1)) for x in word]
    orig_rows = [remap(w, orig_idx) for w in presentation["original_relators"]]
    reduced_rows = [remap(w, free_idx) for w in presentation["reduced_relators"]]
    image_rows = [remap(presentation["reconstruction_words"][str(g)], free_idx) for g in generators]
    pwords = presentation["peripheral_reconstruction_words"]
    periph_rows = {key: [remap(w, free_idx) for w in pwords[key]] for key in ("tail", "head")}
    edge_start_ids = [orig_idx[presentation["edge_start_generator_ids"][e]] for e in EDGES]
    lines = [f"CASE\t{label}",
             f"META\t{len(generators)}\t{len(free)}\t{len(orig_rows)}\t{len(reduced_rows)}",
             "SOURCE\t" + code_text.replace("\t", " "),
             "ORIG_IDS\t" + " ".join(map(str, generators)),
             "FREE_IDS\t" + " ".join(map(str, free)),
             "EDGE_START\t" + " ".join(map(str, edge_start_ids))]
    for w in orig_rows:
        lines.append(f"OR\t{len(w)}\t{word_text(w)}")
    for w in reduced_rows:
        lines.append(f"RR\t{len(w)}\t{word_text(w)}")
    for i, w in enumerate(image_rows):
        lines.append(f"IM\t{i}\t{len(w)}\t{word_text(w)}")
    for key in ("tail", "head"):
        for i, w in enumerate(periph_rows[key]):
            lines.append(f"P{key.upper()}\t{i}\t{len(w)}\t{word_text(w)}")
    return "\n".join(lines) + "\n"

def build_one(case_id, kind, code, output_dir):
    code_text = format_code(code)
    label = case_id if kind == "source" else f"TARGET_{case_id}"
    v, signs, exterior = code
    extraction_code = " ".join(map(str, v)) + "|" + signs + "|" + " ".join(map(str, exterior))
    extraction = hgraph_embed.find_embeddings(label, extraction_code, time.monotonic() + 120.0)
    if extraction.get("status") != "unique_embedding":
        raise RuntimeError(f"{label}: H-curve extraction is {extraction.get('status')}: {extraction.get('reason')}")
    embedding = extraction["embedding"]
    presentation = free_generator_data(embedding)
    serialized = serialize_input(label, code_text, embedding, presentation)
    path = output_dir / f"{label}.txt"
    path.write_text(serialized)
    archived = ARCHIVE / path.name
    if not archived.is_file():
        raise FileNotFoundError(f"missing preserved prepared input: {archived}")
    exact = path.read_bytes() == archived.read_bytes()
    return {
        "id": case_id, "label": label, "kind": kind, "code": code_text,
        "extraction_status": extraction["status"],
        "lane_order_count": extraction["candidate_lane_orders"],
        "embedding": embedding,
        "presentation": presentation,
        "generated_input": path.name,
        "generated_sha256": sha(path),
        "archived_input": str(archived.relative_to(PACKAGE)),
        "archived_sha256": sha(archived),
        "byte_exact_match_to_archived_prepared_input": exact,
    }

def run(output_dir: Path):
    output_dir.mkdir(parents=True, exist_ok=True)
    catalogue_raw = CATALOGUE.read_bytes()
    cases_raw = CASES.read_bytes()
    catalog = json.loads(catalogue_raw)
    cases = json.loads(cases_raw)["cases"]
    target_audit = json.loads(TARGET_PROFILE_AUDIT.read_text())
    alternate_target_ids = {r["id"] for r in target_audit["records"]
                            if r["target_input_kind"] == "alternate_safe_tietze"}
    records = {r["id"]: r for r in catalog["records"] if r.get("space") == "planar"}
    if len(cases) != 36:
        raise RuntimeError(f"expected 36 pinned cases, got {len(cases)}")
    results, alternate_results = [], []
    for case in cases:
        ident = case["id"]
        row = records.get(ident)
        if row is None:
            raise KeyError(f"{ident}: not in pinned planar catalogue")
        gauss = row["gauss"]
        source = (tuple(gauss["visits"]), gauss["signs"], tuple(sorted(gauss["exterior"])))
        declared_source = parse_code(case["source_code"])
        if source != declared_source:
            raise RuntimeError(f"{ident}: catalogue code/exterior differs from pinned case binding")
        target = reverse_rotation(source)
        declared_target = parse_code(case["target_code"])
        if target != declared_target:
            raise RuntimeError(f"{ident}: generated reverse-rotation differs from pinned target code")
        results.append(build_one(ident, "source", source, output_dir))
        target_result = build_one(ident, "target", target, output_dir)
        results.append(target_result)
        if ident in alternate_target_ids:
            alternate_presentation, search = choose_low_rank_presentation(
                target_result["presentation"], len(target[1]))
            label = f"TARGET_{ident}_ALT"
            text = serialize_input(label, target_result["code"], target_result["embedding"],
                                   alternate_presentation)
            alt_name = f"{label}.txt"
            alt_path = output_dir / alt_name
            alt_path.write_text(text)
            alternate_results.append({
                "id": ident, "label": label, "code": target_result["code"],
                "generated_input": alt_name, "generated_sha256": sha(alt_path),
                "presentation": alternate_presentation, "search": search,
            })
    exact_count = sum(r["byte_exact_match_to_archived_prepared_input"] for r in results)
    summary = {
        "schema": "hcurve-code-to-presentation-rebuild-v1",
        "status": "complete" if len(results) == 72 and exact_count == 72 else "mismatch",
        "source_case_count": 36,
        "target_case_count": 36,
        "presentation_count": len(results),
        "alternate_target_count": len(alternate_results),
        "catalogue_snapshot_sha256": hashlib.sha256(catalogue_raw).hexdigest(),
        "cases36_binding_sha256": hashlib.sha256(cases_raw).hexdigest(),
        "source_snapshot_manifest_sha256": sha(HERE / "source_snapshot_manifest.json"),
        "exact_archived_input_matches": exact_count,
        "alternate_target_presentations": alternate_results,
        "generated_output_dir": str(output_dir.resolve()),
        "records": results,
    }
    (output_dir / "rebuild_manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    if exact_count != 72:
        raise RuntimeError(f"only {exact_count}/72 regenerated inputs match archived prepared bytes")
    # Independent geometry, raw-relator, Tietze, reconstruction, and serialization audit.
    from audit_construction import audit_output
    audit = audit_output(output_dir)
    (output_dir / "independent_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    if audit["status"] != "verified":
        raise RuntimeError(f"independent construction audit failed: {audit['error_count']} case failures")
    summary["independent_audit_sha256"] = sha(output_dir / "independent_audit.json")
    summary["independent_audit_status"] = audit["status"]
    summary["independent_audit_checks"] = audit["check_counts"]
    (output_dir / "rebuild_manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: summary[k] for k in ("status", "source_case_count", "target_case_count",
                                               "alternate_target_count", "exact_archived_input_matches", "independent_audit_status",
                                               "generated_output_dir")}, indent=2))
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="directory for 72 freshly generated inputs and audit reports")
    args = parser.parse_args()
    run(args.output_dir.resolve())

if __name__ == "__main__":
    main()
