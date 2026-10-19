#!/usr/bin/env python3
"""Batch established knotoid invariants over the tabulation site JSON."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--research-root", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    ap.add_argument("--manifest", type=Path,
                    help="dataset manifest; catalog paths resolve relative to it")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--max-nodes", type=int, default=2_000_000)
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--limit", type=int, help="benchmark only the first N records")
    ap.add_argument("--groups", action="store_true", help="run restricted S5 and S6 counts")
    args = ap.parse_args()
    root = args.research_root.resolve()
    site = args.site.resolve()
    out = args.output.resolve()
    manifest_path = args.manifest.resolve() if args.manifest else site / "data/manifest.json"
    dataset_manifest = json.loads(manifest_path.read_text())
    dataset_specs = dataset_manifest["datasets"]
    input_paths = [(manifest_path.parent / spec["path"]).resolve() for spec in dataset_specs]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "tmp/independent_equivalence"))
    from affine_orbit_audit import solve_record
    from tools.unresolved_obstructions.signed_height import analyze, ordered_closures
    from tools.unresolved_obstructions.theta_groups import build_theta, restricted_counts

    datasets = []
    for spec, p in zip(dataset_specs, input_paths):
        obj = json.loads(p.read_text())
        for rec in obj["records"]:
            if rec.get("space") != spec["space"]:
                raise ValueError(f"record {rec.get('id')} space disagrees with manifest")
            datasets.append(rec)
    if args.limit is not None:
        datasets = datasets[:args.limit]
    started = time.monotonic()
    exact_cache = {}
    results = []
    for ix, rec in enumerate(datasets):
        gauss = rec["gauss"]
        word = list(map(int, gauss["visits"]))
        signs = gauss["signs"]
        space = rec["space"]
        key = canonical_json({"word": word, "signs": signs})
        if key not in exact_cache:
            result = analyze(word, signs)
            detail = result["details"]
            plus_uppers = [p["shortcut_plus_count"] for p in detail["paths"]]
            minus_uppers = [p["shortcut_minus_count"] for p in detail["paths"]]
            sph = {"status": "complete",
                   "index_and_height": result,
                   "height_bounds": {
                       "h_plus": {"lower_bound": detail["degree_positive"],
                                  "shortcut_upper_bound": min(plus_uppers),
                                  "certified_value": detail["certified_h_plus"]},
                       "h_minus": {"lower_bound": detail["degree_negative"],
                                   "shortcut_upper_bound": min(minus_uppers),
                                   "certified_value": detail["certified_h_minus"]}},
                   "ordered_closures": ordered_closures(word, signs)}
            exact_cache[key] = {"spherical": sph}
        value = {"id": rec["id"], "space": space, "crossings": rec["crossings"],
                 "word_signs_sha256": hashlib.sha256(key.encode()).hexdigest(),
                 "spherical": exact_cache[key]["spherical"]}
        if space == "planar":
            exterior = list(map(int, gauss["exterior"]))
            planar = {}
            for q in (3, 5):
                sol = solve_record(word, signs, exterior, q)
                planar[f"W{1 if q == 3 else 2}"] = {
                    "field": q,
                    "tuple_multiset": sol["tuples"],
                }
            value["planar_affine"] = {"status": "complete", "exterior": exterior,
                                      "signatures": planar}
        else:
            value["planar_affine"] = {"status": "not_applicable",
                                      "reason": "spherical record has no designated planar exterior"}
        results.append(value)
        if (ix + 1) % 25 == 0:
            print(f"fast {ix+1}/{len(datasets)} elapsed={time.monotonic()-started:.1f}s", flush=True)

    group_results = {}
    if args.groups:
        unique = {}
        for rec in datasets:
            gauss = rec["gauss"]
            key = canonical_json({"word": list(map(int, gauss["visits"])), "signs": gauss["signs"]})
            unique.setdefault(key, {"word": list(map(int, gauss["visits"])), "signs": gauss["signs"],
                                    "record_ids": []})["record_ids"].append(rec["id"])
        for gi, (key, item) in enumerate(unique.items(), 1):
            counts = {}
            try:
                theta = build_theta(item["word"], item["signs"])
                theta_reversal = build_theta(item["word"], item["signs"], reversed_orientation=True)
                for group in ("S5", "S6"):
                    c = restricted_counts(theta, group, max_nodes=args.max_nodes,
                                          time_limit_seconds=args.seconds)
                    counts[group] = {**c.to_dict(), "orientation": "input"}
                    rc = restricted_counts(theta_reversal, group, max_nodes=args.max_nodes,
                                           time_limit_seconds=args.seconds)
                    counts[group + "_reversal"] = {**rc.to_dict(), "orientation": "reversal"}
            except Exception as e:
                counts = {name: {"group": name.removesuffix("_reversal"),
                                 "orientation": "reversal" if name.endswith("_reversal") else "oriented",
                                 "status": "unknown", "raw_count": None,
                                 "reason": f"{type(e).__name__}: {e}"}
                          for name in ("S5", "S6", "S5_reversal", "S6_reversal")}
            group_results[hashlib.sha256(key.encode()).hexdigest()] = {
                "word": item["word"], "signs": item["signs"],
                "record_ids": item["record_ids"], "counts": counts,
                "reversal_counts": {g: counts[g + "_reversal"] for g in ("S5", "S6")}}
            if gi % 5 == 0:
                print(f"groups {gi}/{len(unique)} elapsed={time.monotonic()-started:.1f}s", flush=True)
    manifest = {"schema": "knotoid-invariants-batch-v1", "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "sources": {"manifest": manifest_path.name, "manifest_sha256": sha(manifest_path),
                            "catalogues": [{"path": spec["path"], "sha256": sha(p),
                                            "space": spec["space"], "id": spec.get("id")}
                                           for spec, p in zip(dataset_specs, input_paths)],
                            "adapter": {"path": Path(__file__).name, "sha256": sha(Path(__file__))},
                            "affine_solver": sha(root / "tmp/independent_equivalence/affine_orbit_audit.py"),
                            "signed_height": sha(root / "tools/unresolved_obstructions/signed_height.py"),
                            "theta_groups": sha(root / "tools/unresolved_obstructions/theta_groups.py"),
                            "conversion_audit": sha(root / "biquandle_certificates/tools/conversion_audit.py"),
                            "closure_diagnostic": sha(root / "tmp/independent_equivalence/closure_diagnostic.py"),
                            "theta_diagrams": sha(root / "tmp/independent_equivalence/theta_diagrams.py")},
                "settings": {"max_nodes": args.max_nodes, "seconds_per_group_count": args.seconds,
                             "exact_word_sign_cache_only": True, "limited_records": args.limit},
                "record_count": len(results), "unique_exact_oriented_codes": len(exact_cache),
                "elapsed_seconds": time.monotonic()-started,
                "records": results, "group_counts": group_results}
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix(out.suffix + ".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(out)
    print(f"wrote {out}; records={len(results)} unique={len(exact_cache)} groups={len(group_results)} elapsed={manifest['elapsed_seconds']:.2f}s")


if __name__ == "__main__":
    main()
