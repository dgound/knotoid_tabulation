#!/usr/bin/env python3
"""Rebuild and independently cross-check the final finite-data symmetry table."""
from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "inputs"
S5 = ROOT / "proofs/bit7_s5"
FIVE = ROOT / "proofs/5_99"
OUT = ROOT / "aggregate"


def read_json(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gauss_code(v, signs, exterior):
    return ",".join(map(str, v)) + "|" + signs + "|" + ",".join(map(str, exterior))


def parse_code(code):
    visits, signs, exterior = code.split("|")
    return {"visits": [int(x) for x in visits.split(",")], "signs": signs,
            "exterior": [int(x) for x in exterior.split(",") if x]}


def transform_code(code, bit):
    visits = list(code["visits"])
    signs = code["signs"]
    exterior = list(code["exterior"])
    n = len(signs)
    if bit & 4:
        visits.reverse()
        exterior = [2 * n - x for x in exterior]
    if bit & 1:
        visits = [-x for x in visits]
    if bool(bit & 1) ^ bool(bit & 2):
        signs = "".join("+" if c == "-" else "-" for c in signs)
    labels, out, new_signs = {}, [], [""] * n
    for x in visits:
        label = abs(x)
        if label not in labels:
            labels[label] = len(labels) + 1
            new_signs[labels[label] - 1] = signs[label - 1]
        out.append((1 if x > 0 else -1) * labels[label])
    return {"visits": out, "signs": "".join(new_signs), "exterior": sorted(exterior)}


def id_number(ident):
    return tuple(map(int, ident.split("_")))


def apply_overlay(record, bit, status, evidence):
    operations = record["operations"]["rotation_up_to_reversal"]
    matches = [entry for entry in operations if entry["bit"] == bit]
    assert len(matches) == 1, (record["id"], bit)
    matches[0]["status"] = status
    matches[0]["evidence"] = evidence
    record["rotation_up_to_reversal"] = status


def main():
    rows = [json.loads(line) for line in (INPUT / "up_to_reversal_per_diagram.jsonl").read_text().splitlines() if line.strip()]
    assert len(rows) == 1293
    by_key = {(r["space"], r["id"]): r for r in rows}
    assert len(by_key) == len(rows)

    cases_doc = read_json(S5 / "cases36.json")
    cases = {c["id"]: c for c in cases_doc["cases"]}
    result_doc = read_json(S5 / "results.json")
    result_cases = {c["id"]: c for c in result_doc["cases"]}
    root = read_json(S5 / "root_final_verification.json")
    assert root["status"] == "verified" and root["planar_cases_checked"] == 36
    assert result_doc["status"] == "FINAL_ROOT_REVIEW_PASSED"
    assert len(cases) == len(result_cases) == 36 and cases.keys() == result_cases.keys()
    assert cases_doc["case_count"] == 36 and cases_doc["root_verified_all_targets"] is True

    # Bind all 36 invariant negatives to exact catalogue source and transformed target.
    catalogue = read_json(INPUT / "planar-through-5.json")
    catalog = {r["id"]: r for r in catalogue["records"]}
    for ident, case in cases.items():
        r = by_key[("planar", ident)]
        assert r["crossings"] in (4, 5)
        assert case["source_equals_authoritative_catalog"] is True
        assert case["target_equals_reverse_rotation"] is True
        assert ident in catalog
        g = catalog[ident]["gauss"]
        assert gauss_code(g["visits"], g["signs"], g["exterior"]) == case["source_code"], ident
        assert gauss_code(r["operations"]["rotation_up_to_reversal"][1]["target_code"]["visits"],
                          r["operations"]["rotation_up_to_reversal"][1]["target_code"]["signs"],
                          r["operations"]["rotation_up_to_reversal"][1]["target_code"]["exterior"]) == case["target_code"], ident
        proof = result_cases[ident]
        assert proof["source_code"] == case["source_code"]
        assert proof["bit7_target_code"] == case["target_code"]
        assert proof["s5_full_profile_status"] == "complete_mismatch"
        assert proof["target_profile_status"] == "independent_exact_bit7_profile_match"
        assert transform_code(parse_code(case["source_code"]), 7) == parse_code(case["target_code"])
        assert transform_code(parse_code(case["source_code"]), 7) == next(
            x["target_code"] for x in r["operations"]["rotation_up_to_reversal"] if x["bit"] == 7)
        assert proof["witness"]["profile"]["homomorphism_count"] != proof["witness"]["bit7_transformed_profile"]["homomorphism_count"]
        apply_overlay(r, 7, "no", [{"source": "proofs/bit7_s5/results.json",
                                     "case_id": ident,
                                     "claim": "complete S5 profile mismatch under bit 7",
                                     "root_review": "proofs/bit7_s5/root_final_verification.json",
                                     "historical_source_location": "symmetry_recomputation_20261201/up_to_reversal/planar_exterior_s5_20261201/results.json"}])
        # Bit 3 was already independently negative in the input snapshot.
        bit3 = next(x for x in r["operations"]["rotation_up_to_reversal"] if x["bit"] == 3)
        assert bit3["status"] == "no"
        r["rotation_up_to_reversal"] = "no"

    # The remaining prior unknown is resolved by the replayed 59-move fixed-point certificate.
    r599 = by_key[("planar", "5_99")]
    verification = read_json(FIVE / "root_symmetry_verification.json")
    assert verification["path_length"] == 59 and verification["exact_fixed_code_equality"] is True
    assert verification["conclusion"].startswith("5_99 is rotatable up to reversal")
    cert = FIVE / "fixed_point_depth59_certificate.tsv"
    manifest = FIVE / "fixed_point_depth59_manifest.tsv"
    assert sha(cert) == verification["certificate_sha256"]
    assert sha(manifest) == verification["manifest_sha256"]
    source599 = catalog["5_99"]["gauss"]
    assert source599 == parse_code(verification["source"])
    fixed = parse_code(verification["fixed_diagram"])
    assert fixed == parse_code(verification["reverse_rotation_image"])
    assert transform_code(fixed, 7) == fixed
    bit7 = next(x for x in r599["operations"]["rotation_up_to_reversal"] if x["bit"] == 7)
    assert bit7["target_code"] == transform_code(source599, 7)
    cert_lines = cert.read_text().splitlines()
    cert_header = cert_lines[0].split("\t")
    assert cert_header[3] == verification["fixed_diagram"] == cert_header[4]
    manifest_lines = manifest.read_text().splitlines()
    assert manifest_lines[0].split("\t")[1:] == [verification["source"], verification["fixed_diagram"]]
    apply_overlay(r599, 7, "yes", [{"source": "proofs/5_99/fixed_point_depth59_certificate.tsv",
                                     "sha256": sha(cert), "path_length": 59,
                                     "fixed_code": verification["fixed_diagram"],
                                     "root_replay": "verified-oriented-v1 saved_fixed_point_depth59_candidate identity 59",
                                     "historical_source_location": "symmetry_recomputation_20261201/up_to_reversal/original_5_99_audit/checkpoint_states/fixed_point_depth59_certificate.tsv"},
                                    {"source": "proofs/5_99/fixed_point_depth59_independent_verification.json",
                                     "verified": 1, "failed": 0, "inconclusive": 0,
                                     "historical_source_location": "symmetry_recomputation_20261201/up_to_reversal/original_5_99_audit/checkpoint_states/fixed_point_depth59_independent_verification.json"}])
    assert r599["operations"]["rotation_up_to_reversal"][0]["status"] == "no"
    r599["rotation_up_to_reversal"] = "yes"

    # Nothing remains unresolved; preserve original mirror classifications.
    assert all(r["rotation_up_to_reversal"] in ("yes", "no") for r in rows)
    assert all(r["mirror_up_to_reversal"] in ("yes", "no") for r in rows)
    rows.sort(key=lambda r: (r["space"], r["crossings"], int(r["id"].split("_")[1])))
    with (OUT / "final_per_diagram.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")

    old = read_json(INPUT / "old_tables.json")["tables"]
    strong = read_json(INPUT / "old_tables.json")["strongly_achiral_from_adjacent_prose"]
    old_strong_ids = {"planar": set(strong["planar"]), "spherical": set(strong["sphere"])}
    space_to_table = {"planar": "planar_summary", "spherical": "sphere_summary"}
    aggregate = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        sp, ident = r["space"], r["id"]
        if r["rotation_up_to_reversal"] == "yes":
            aggregate[sp][r["crossings"]]["rotatable_all"].append(ident)
        if r["mirror_up_to_reversal"] == "yes":
            aggregate[sp][r["crossings"]]["mirror_all"].append(ident)
        if r["rotation_up_to_reversal"] == "yes" and r["mirror_up_to_reversal"] == "yes":
            aggregate[sp][r["crossings"]]["strong"].append(ident)

    expected = {
        "planar": {1: (1, 0, 0), 2: (3, 1, 0), 3: (12, 0, 0), 4: (41, 4, 1), 5: (163, 0, 0)},
        "spherical": {1: (0, 0, 0), 2: (0, 0, 0), 3: (1, 0, 0), 4: (0, 0, 1), 5: (5, 0, 0), 6: (7, 3, 1)},
    }
    names = ("rotatable_excluding_strongly_achiral", "achiral_excluding_strongly_achiral", "strongly_achiral")
    summary = {"schema": "final-symmetry-aggregate-v1", "unknown_count": 0, "spaces": {}}
    tex = {"planar": [], "spherical": []}
    for sp, crossings in expected.items():
        summary["spaces"][sp] = {"crossings": {}, "totals": {"rotatable": 0, "mirror": 0, "strong": 0}}
        table = old[space_to_table[sp]]["rows"]
        for n, exp in crossings.items():
            values = aggregate[sp][n]
            strong_ids = set(values["strong"])
            values["rotatable"] = [ident for ident in values["rotatable_all"] if ident not in strong_ids]
            values["mirror"] = [ident for ident in values["mirror_all"] if ident not in strong_ids]
            rot, mir, strong_count = (len(values[k]) for k in ("rotatable", "mirror", "strong"))
            got = (rot, mir, strong_count)
            assert got == exp, (sp, n, got, exp)
            row = table[str(n)]
            prime_count = sum(r["space"] == sp and r["crossings"] == n for r in rows)
            assert row["prime"] == prime_count
            assert (row[names[0]], row[names[1]], row[names[2]]) == got
            # Also verify exact historical starred ID sets, not only counts.
            old_rot = set(old["rotatable_planar" if sp == "planar" else "rotatable_sphere"]["ids_by_crossings"][str(n)])
            assert set(values["rotatable"]) == old_rot
            prose_key = "planar" if sp == "planar" else "sphere"
            old_mirror = set(read_json(INPUT / "old_tables.json")["achiral_but_not_strongly_achiral_from_adjacent_prose"][prose_key])
            old_mirror_at_n = {ident for ident in old_mirror if int(ident.split("_")[0]) == n}
            old_strong_at_n = {ident for ident in old_strong_ids[sp] if int(ident.split("_")[0]) == n}
            assert set(values["mirror"]) == old_mirror_at_n
            assert set(values["strong"]) == old_strong_at_n
            entry = {"rotatable_star": sorted(values["rotatable"], key=id_number), "mirror_star": sorted(values["mirror"], key=id_number), "strong": sorted(values["strong"], key=id_number)}
            summary["spaces"][sp]["crossings"][str(n)] = entry
            for key, value in zip(("rotatable", "mirror", "strong"), got):
                summary["spaces"][sp]["totals"][key] += value
            tex[sp].append(f"{n} & {rot} & {mir} & {strong_count} " + r"\\")
        totals = tuple(summary["spaces"][sp]["totals"][k] for k in ("rotatable", "mirror", "strong"))
        expected_total = (220, 5, 1) if sp == "planar" else (13, 3, 2)
        assert totals == expected_total
        table_total = table["Total"]
        assert (table_total[names[0]], table_total[names[1]], table_total[names[2]]) == totals
        tex[sp].append(f"\\text{{Total}} & {totals[0]} & {totals[1]} & {totals[2]} " + r"\\")
    summary["provenance"] = {
        "base_snapshot_sha256": sha(INPUT / "up_to_reversal_per_diagram.jsonl"),
        "old_tables_sha256": sha(INPUT / "old_tables.json"),
        "catalogue_snapshot_sha256": sha(INPUT / "planar-through-5.json"),
        "bit7_cases_sha256": sha(S5 / "cases36.json"),
        "bit7_results_sha256": sha(S5 / "results.json"),
        "bit7_root_verification_sha256": sha(S5 / "root_final_verification.json"),
        "5_99_certificate_sha256": sha(cert),
        "5_99_root_verification_sha256": sha(FIVE / "root_symmetry_verification.json"),
        "5_99_independent_replay_audit_sha256": sha(FIVE / "independent_replay_audit.json"),
        "counts_checked_against": "old_tables.json exact rotatable ID lists, mirror/strong count rows",
    }
    (OUT / "final_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    with (OUT / "final_counts.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["space", "crossings", "prime_count", "rotatable_star", "mirror_star", "strongly_achiral"])
        for sp in ("planar", "spherical"):
            table = old[space_to_table[sp]]["rows"]
            for n, entry in summary["spaces"][sp]["crossings"].items():
                w.writerow([sp, n, table[n]["prime"], len(entry["rotatable_star"]), len(entry["mirror_star"]), len(entry["strong"])])
            totals = summary["spaces"][sp]["totals"]
            w.writerow([sp, "Total", table["Total"]["prime"], totals["rotatable"], totals["mirror"], totals["strong"]])
    (OUT / "tex_rows.tex").write_text("% Generated by build_final_aggregate.py; star excludes strong achirality.\n" +
       "% Planar rows\n" + "\n".join(tex["planar"]) + "\n\n% Spherical rows\n" + "\n".join(tex["spherical"]) + "\n")
    for sp in ("planar", "spherical"):
        (OUT / f"{sp}_id_lists.md").write_text("\n".join(
            f"n={n}: rotatable* {', '.join(v['rotatable_star']) or '—'}; mirror* {', '.join(v['mirror_star']) or '—'}; strong {', '.join(v['strong']) or '—'}"
            for n, v in summary["spaces"][sp]["crossings"].items()) + "\n")
    print("verified rows", len(rows), "S5 negatives", len(cases), "5_99 certificate YES")
    print("planar totals", summary["spaces"]["planar"]["totals"])
    print("spherical totals", summary["spaces"]["spherical"]["totals"])


if __name__ == "__main__":
    main()
