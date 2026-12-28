#!/usr/bin/env python3
"""Independently audit fresh Rust composite witnesses with Python face deletion.

This validates positive certificates only. It does not recompute invariants or
claim that diagrams without witnesses are prime. All input files are explicit
CLI arguments so the script can be retained and rerun against a fresh output.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

MAX_INPUT = 256 * 1024 * 1024
MARKER = "certified_composite_v2=positive"
TRIVIAL_LOOP = "1=1/1"
TRIVIAL_DBC = "v^1=1/1"

def bounded_read(path):
    p = Path(path)
    if p.stat().st_size > MAX_INPUT:
        raise ValueError(f"{p} exceeds the 256 MiB audit input limit")
    return p.read_bytes()

def load_verifiers(repo):
    audit = Path(repo) / "proofs/planar_up_to_five/primeness/scripts/audit"
    sys.path.insert(0, str(audit))
    sys.path.insert(0, str(audit.parent / "vendor"))
    import verify_products
    import verify_local_knots
    from tools.lower_crossing.polynomials import GaussDiagram, involution_images
    return verify_products, verify_local_knots, GaussDiagram, involution_images

def unescape(value):
    # Reverse classification.rs escaped() with a sentinel for literal slashes.
    sentinel = "\x00"
    return (value.replace("\\\\", sentinel).replace("\\t", "\t")
            .replace("\\n", "\n").replace("\\r", "\r").replace(sentinel, "\\"))

def parse_gc(value):
    if value == "empty_diagram":
        return (), (), (0,)
    fields = unescape(value).split("\t")
    if len(fields) != 3:
        raise ValueError(f"malformed escaped Gauss code: {value!r}")
    code = tuple(map(int, fields[0].split())) if fields[0].strip() else ()
    signs = tuple(1 if x == "+" else -1 for x in fields[1])
    if any(x not in "+-" for x in fields[1]):
        raise ValueError("invalid crossing signs")
    ext = tuple(map(int, fields[2].split())) if fields[2].strip() else ()
    return code, signs, ext

def canonical(record):
    code, signs, ext = record
    labels, nc, ns = {}, [], []
    for x in code:
        old = abs(x)
        if old not in labels:
            labels[old] = len(labels) + 1
            if old < 1 or old > len(signs):
                raise ValueError("crossing label outside sign vector")
            ns.append(signs[old - 1])
        nc.append(labels[old] * (1 if x > 0 else -1))
    if len(nc) % 2 or len(ns) * 2 != len(nc):
        raise ValueError("invalid Gauss code lengths")
    if any(nc.count(k) != 1 or nc.count(-k) != 1 for k in range(1, len(ns) + 1)):
        raise ValueError("each crossing must occur once with each sign")
    return tuple(nc), tuple(ns), tuple(sorted(set(ext)))

def orbit(record, GaussDiagram, involution_images):
    c, s, e = canonical(record)
    g = GaussDiagram(c, s, e)
    return {canonical((x.diagram.crossings, x.diagram.signs, x.diagram.exterior_arcs))
            for x in involution_images(g)}

def code_text(record):
    c, s, e = canonical(record)
    return (" ".join(map(str, c)), "".join("+" if x == 1 else "-" for x in s),
            " ".join(map(str, e)))

def field_key(fields):
    return canonical((tuple(map(int, fields["gauss_code"].split())) if fields["gauss_code"].strip() else (),
                      tuple(1 if x == "+" else -1 for x in fields["crossing_signs"]),
                      tuple(map(int, fields["exterior_arcs"].split())) if fields["exterior_arcs"].strip() else ()))

def load_factors(path):
    raw = bounded_read(path)
    lines = raw.decode("utf-8").splitlines()
    if len(lines) < 4 or lines[0] != "#schema=knotoid-factor-invariants-v1":
        raise ValueError("unsupported factor sidecar schema")
    source_hash = lines[1].removeprefix("#source_sha256=")
    if len(source_hash) != 64 or any(c not in "0123456789abcdefABCDEF" for c in source_hash):
        raise ValueError("bad factor source hash")
    if not lines[2].startswith("#max_crossings="):
        raise ValueError("missing factor crossing bound")
    header = lines[3].split("\t")
    index = {}
    for lineno, line in enumerate(lines[4:], 5):
        if not line:
            continue
        row = dict(zip(header, line.split("\t")))
        if len(row) != len(header):
            raise ValueError(f"malformed factor row {lineno}")
        key = field_key(row)
        if key in index:
            raise ValueError(f"duplicate factor code at row {lineno}")
        nontrivial = row["loop_arrow_key"] != TRIVIAL_LOOP or row["dbc_key"] != TRIVIAL_DBC
        index[key] = nontrivial
    return index, hashlib.sha256(raw).hexdigest(), source_hash

def parse_witness(token):
    parts = token.split(":", 5)
    if len(parts) != 6 or not parts[0].startswith("composite_witness="):
        raise ValueError("malformed composite witness token")
    return (parse_gc(parts[0].split("=", 1)[1]), parts[1], int(parts[2]), int(parts[3]),
            parse_gc(parts[4]), parse_gc(parts[5]))

def row_value(record, key):
    for token in record.split(";"):
        token = token.strip()
        if token.startswith(key + "="):
            return token[len(key) + 1:]
    return None

def history_sources(diagnostic):
    marker = "consolidated_target_history_v1="
    if marker not in diagnostic:
        return []
    payload = diagnostic.split(marker, 1)[1].split(";", 1)[0]
    out = []
    for item in payload.split(","):
        try:
            out.append(parse_gc(bytes.fromhex(item).decode("utf-8")))
        except Exception as exc:
            raise ValueError(f"invalid target history entry: {exc}") from exc
    return out

def iter_tsv(path):
    p = Path(path)
    if p.stat().st_size > MAX_INPUT:
        raise ValueError(f"{p} exceeds the 256 MiB audit input limit")
    with p.open(encoding="utf-8", newline="") as f:
        yield from csv.reader(f, delimiter="\t")

def membership_sources(prefix):
    classes, row_class = {}, {}
    header_seen = False
    for r in iter_tsv(str(prefix) + ".consolidation.tsv"):
        if not r:
            continue
        if not header_seen:
            if r[0] == "class":
                header_seen = True
            continue
        if not r[0].isdigit() or len(r) != 11:
            break
        members = [int(x) for x in r[5].split(",") if x]
        cid = int(r[0])
        classes[cid] = {"status": r[2], "members": members, "representative": parse_gc(r[8])}
        for m in members:
            if m in row_class:
                raise ValueError(f"source row {m} occurs in multiple components")
            row_class[m] = cid
    sources = defaultdict(set)
    statuses = {}
    for i, r in enumerate(iter_tsv(prefix), 1):
        if not r or r[0].startswith("#"):
            continue
        if len(r) < 3:
            raise ValueError(f"malformed classified row {i}")
        statuses[i] = r[-1]
        if r[0] == "empty_diagram":
            sources[i].add(canonical(parse_gc("empty_diagram")))
        else:
            sources[i].add(canonical(parse_gc("\t".join(r[:3]))))
    for cid, c in classes.items():
        c["sources"] = {canonical(c["representative"])}
        for m in c["members"]:
            c["sources"].update(sources.get(m, ()))
    return classes, row_class, statuses

def check_witness(w, factor_index, vp, vl):
    source, kind, start, end, a, b = w
    source, a, b = canonical(source), canonical(a), canonical(b)
    if not factor_index.get(a, False) or not factor_index.get(b, False):
        raise ValueError("factor code missing from sidecar or invariant values trivial")
    n = len(source[0])
    if kind == "closed_prefix":
        cut = end
        if start != 0 or not (0 < cut < n) or len(a[0]) != cut:
            raise ValueError("invalid prefix cut bounds")
        la = {abs(x) for x in source[0][:cut]}
        lb = {abs(x) for x in source[0][cut:]}
        if la & lb:
            raise ValueError("prefix split shares crossing labels")
        if vp.restrict_to_factor(source, cut, True) != a or vp.restrict_to_factor(source, cut, False) != b:
            raise ValueError("Python dual-face deletion does not recover prefix factors")
        if not (len(a[0]) in a[2] or 0 in b[2]):
            raise ValueError("prefix product violates normal-factor endpoint admissibility")
    elif kind == "internal_block":
        i, j = start, end
        if not (0 < i < j < n):
            raise ValueError("invalid internal block cuts")
        labels = {abs(x) for x in source[0][i:j]}
        if not labels or labels & ({abs(x) for x in source[0][:i]} | {abs(x) for x in source[0][j:]}):
            raise ValueError("internal block is not crossing-closed")
        sf = vp.faces(source[0], source[1])
        owner = {h: idx for idx, f in enumerate(sf) for h in f}
        if owner[i, 0] != owner[j, 0] or owner[i, 1] != owner[j, 1]:
            raise ValueError("internal block boundary sides do not match")
        host = vl.induced(source, list(range(i)) + list(range(j, n)), set(range(i + 1, j)), False)
        knot = vl.induced(source, list(range(i, j)), set(range(i)) | set(range(j + 1, n + 1)))
        if canonical(host) != a or canonical(knot) != b:
            raise ValueError("Python dual-face deletion does not recover internal factors")
        if not (0 in b[2] and len(b[0]) in b[2]):
            raise ValueError("internal inserted factor lacks both outer endpoints")
    else:
        raise ValueError(f"unknown witness split type {kind!r}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--classified-prefix", required=True, type=Path)
    ap.add_argument("--factor-data", required=True, type=Path)
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--source-map", type=Path)
    ap.add_argument("--targets", type=Path)
    ap.add_argument("--false-positive-source-row", type=int)
    ap.add_argument("--input-row-map", type=Path)
    ap.add_argument("--require-trivial-connected", action="store_true")
    args = ap.parse_args()
    vp, vl, GaussDiagram, involution_images = load_verifiers(args.repo)
    factor_index, factor_file_hash, factor_source_hash = load_factors(args.factor_data)
    classes, row_class, row_status = membership_sources(args.classified_prefix)
    errors, parser_errors, geometry_errors, membership_errors, factor_errors, status_errors = [], [], [], [], [], []
    distinct, class_witnesses, covered = {}, set(), set()

    def report_error(category, message):
        errors.append(message)
        {"parser": parser_errors, "geometry": geometry_errors,
         "membership": membership_errors, "factor": factor_errors,
         "status": status_errors}[category].append(message)
    if not classes:
        report_error("membership", "consolidation contains no classes")
    if set(row_class) != set(row_status):
        report_error("membership", f"classified rows not covered exactly once by consolidation membership: classified={len(row_status)}, mapped={len(row_class)}")
    needed_history = defaultdict(set)
    diag_path = str(args.classified_prefix) + ".diagnostics.tsv"
    diagnostics_seen = set()
    for d in iter_tsv(diag_path):
        if not d or not d[0].isdigit():
            continue
        row = int(d[0]); diagnostics_seen.add(row)
        if len(d) < 3:
            continue
        diag = unescape(d[2])
        witness_tokens = [x.strip() for x in diag.split(";") if x.strip().startswith("composite_witness=")]
        has_marker = MARKER in [x.strip() for x in diag.split(";")]
        if has_marker and not witness_tokens:
            report_error("status", f"row {row}: certified marker has no witness")
        cid = row_class.get(row)
        if row_status.get(row) == "composite" and (cid is None or classes[cid]["status"] != "composite"):
            report_error("membership", f"row {row}: composite status does not map to a composite component")
        for token in witness_tokens:
            try:
                if token not in distinct:
                    try:
                        witness = parse_witness(token)
                    except Exception as exc:
                        report_error("parser", f"row {row}: {exc}")
                        continue
                    try:
                        check_witness(witness, factor_index, vp, vl)
                    except Exception as exc:
                        msg = str(exc)
                        category = "factor" if "factor code missing" in msg or "invariant values trivial" in msg else "geometry"
                        report_error(category, f"row {row}: {msg}")
                        continue
                    distinct[token] = witness
                    vp.faces.cache_clear()
                witness = distinct[token]
                if cid is None:
                    report_error("membership", f"row {row}: witness row is absent from consolidation membership")
                    continue
                source_images = orbit(witness[0], GaussDiagram, involution_images)
                if not source_images.intersection(classes[cid]["sources"]):
                    needed_history[cid].update(source_images)
                class_witnesses.add((cid, token))
                covered.add(cid)
            except Exception as exc:
                report_error("parser", f"row {row}: {exc}")
        if row_status.get(row) == "composite" and not has_marker:
            report_error("status", f"row {row}: composite status lacks {MARKER}")
    if diagnostics_seen != set(row_status):
        report_error("membership", f"diagnostics rows do not cover classified rows: classified={len(row_status)}, diagnostics={len(diagnostics_seen)}")
    # Scan saved source/search fields and encoded histories only for witness
    # sources not already matched to an input row or component representative.
    matched_history = defaultdict(set)
    for d in iter_tsv(diag_path):
        if not d or not d[0].isdigit() or len(d) < 3:
            continue
        row = int(d[0]); cid = row_class.get(row)
        if cid is None or not needed_history.get(cid):
            continue
        diag = unescape(d[2])
        candidates = []
        for attr in ("source_gc", "search_target", "reduction_target"):
            value = row_value(diag, attr)
            if value:
                try: candidates.append(parse_gc(value))
                except ValueError: pass
        candidates.extend(history_sources(diag))
        wanted = needed_history[cid]
        matched_history[cid].update(canonical(x) for x in candidates if canonical(x) in wanted)
    for cid, token in class_witnesses:
        witness = distinct[token]
        source_images = orbit(witness[0], GaussDiagram, involution_images)
        if not source_images.intersection(classes[cid]["sources"] | matched_history[cid]):
            report_error("membership", f"class {cid}: witness source is not a member source, representative, or saved target history")
    composite_classes = {cid for cid, c in classes.items() if c["status"] == "composite"}
    for cid in sorted(composite_classes - covered):
        report_error("status", f"class {cid}: composite component has no independently valid witness")
    for row, status in row_status.items():
        if status == "composite" and row_class.get(row) not in covered:
            report_error("status", f"row {row}: composite row is not covered by a verified witness in its component")
    zero_partition = None
    false_positive = None
    if args.source_map or args.targets:
        if not args.source_map or not args.targets:
            report_error("membership", "both --source-map and --targets are required for source partition auditing")
        else:
            target_to_candidate = {}
            for candidate_row, row in enumerate(iter_tsv(args.targets), 1):
                if candidate_row == 1:
                    continue
                if row and row[0].isdigit():
                    target_to_candidate[int(row[0])] = candidate_row - 1
            partition_zero_classes = set()
            partition_zero_sources = 0
            partition_zero_missing = 0
            false_info = None
            for row in iter_tsv(args.source_map):
                if not row or row[0] == "source_row" or not row[0].isdigit():
                    continue
                source_row, partition_id, target_id = int(row[0]), int(row[1]), int(row[2])
                candidate = target_to_candidate.get(target_id)
                cid = row_class.get(candidate) if candidate is not None else None
                if partition_id == 0:
                    partition_zero_sources += 1
                    if cid is None:
                        partition_zero_missing += 1
                    else:
                        partition_zero_classes.add(cid)
                if args.false_positive_source_row == source_row:
                    false_info = {"source_row": source_row, "candidate_row": candidate,
                                  "class": cid, "class_status": classes[cid]["status"] if cid is not None else None}
            zero_partition = {"source_rows": partition_zero_sources,
                              "mapped_classes": sorted(partition_zero_classes),
                              "unique_class_count": len(partition_zero_classes),
                              "unmapped_source_rows": partition_zero_missing,
                              "component_statuses": {str(cid): classes[cid]["status"] for cid in sorted(partition_zero_classes)}}
            if partition_zero_missing:
                report_error("membership", "partition 0 has source rows without a fresh component mapping")
            if args.require_trivial_connected and len(partition_zero_classes) != 1:
                report_error("status", "partition 0 is not connected to exactly one fresh component")
            if args.false_positive_source_row is not None:
                false_positive = false_info
                if false_info is None or false_info["class"] is None:
                    report_error("membership", f"false-positive source row {args.false_positive_source_row} has no fresh component mapping")
                elif false_info["class_status"] == "composite":
                    report_error("status", f"false-positive source row {args.false_positive_source_row} was incorrectly marked composite")
                if args.input_row_map and false_positive is not None:
                    generator_id = None
                    for mapped in iter_tsv(args.input_row_map):
                        if mapped and mapped[0] == "input_row":
                            continue
                        if len(mapped) >= 3 and mapped[0].isdigit() and int(mapped[0]) == args.false_positive_source_row:
                            generator_id = int(mapped[2])
                            break
                    if generator_id is None:
                        report_error("membership", f"fresh input row {args.false_positive_source_row} has no generator identity mapping")
                    else:
                        false_positive["generator_id"] = generator_id
    report = {
        "schema": "independent-composite-audit-v1",
        "classified_prefix": str(args.classified_prefix),
        "classified_sha256": hashlib.sha256(bounded_read(args.classified_prefix)).hexdigest(),
        "factor_sidecar_sha256": factor_file_hash,
        "factor_source_sha256": factor_source_hash,
        "classes": len(classes),
        "component_status_counts": dict(Counter(c["status"] for c in classes.values())),
        "classified_row_status_counts": dict(Counter(row_status.values())),
        "composite_classes": len(composite_classes),
        "covered_composite_classes": len(composite_classes & covered),
        "distinct_witnesses": len(distinct),
        "membership_checked_via": "consolidation member_rows plus classified source rows, representatives, diagnostics source/search targets, and decoded target history",
        "polynomial_values_recomputed": False,
        "scope": "independent planar geometry and exact sidecar lookup for persisted positive witnesses only; no primeness claim for missing witnesses",
        "errors": errors,
        "parser_errors": parser_errors,
        "geometry_errors": geometry_errors,
        "membership_errors": membership_errors,
        "factor_certificate_errors": factor_errors,
        "status_coverage_errors": status_errors,
        "partition_zero": zero_partition,
        "false_positive_source": false_positive,
        "verified": not errors,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
