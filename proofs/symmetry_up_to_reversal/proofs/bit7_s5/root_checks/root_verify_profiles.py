"""Reparse every complete source, target, and alternate-normalization profile."""
from pathlib import Path
import hashlib
import json

BASE = Path(__file__).resolve().parent.parent
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def read_profile(path):
    meta, profile = {}, {}
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if f[0] == "P":
            key = tuple(tuple(int(x) for x in t.split(",")) for t in f[1:6]) + (int(f[6]), int(f[7]))
            assert key not in profile
            profile[key] = int(f[8])
        else:
            meta[f[0]] = f[1]
    assert meta["status"] == "complete"
    assert int(meta["assignments_examined"]) == int(meta["normalized_assignments"]) == 12096000
    assert int(meta["raw_assignments"]) == 207360000
    assert int(meta["accepted_reduced_assignments_unweighted"]) == int(meta["original_relators_reconstructed_and_verified"])
    assert sum(profile.values()) == int(meta["weighted_homomorphism_count"])
    assert len(profile) == int(meta["profile_entries"])
    return meta, profile

def transform(k):
    return (k[0], k[4], k[3], k[2], k[1], k[6], k[5])

def main():
    cases = json.loads((BASE/"cases36.json").read_text())["cases"]
    primary = json.loads((BASE/"s5/batch_summary.json").read_text())
    rows = {r["id"]: r for r in primary["results"]}
    targets = {r["id"]: r for r in json.loads((BASE/"root_checks/target_run_manifest.json").read_text())["cases"]}
    target_alt = {r["id"]: r for r in json.loads((BASE/"root_checks/target_alt_tietze_manifest.json").read_text())["records"]}
    alternates = {r["id"]: r for r in json.loads((BASE/"s5/root_checks/alternate_normalization/comparison.json").read_text())["cases"]}
    assert len(cases) == 36 and set(rows) == set(targets) == set(alternates) == {c["id"] for c in cases}
    results = []
    for case in cases:
        name = case["id"]
        r, alt = rows[name], alternates[name]
        assert sha(r["result_path"]) == r["result_sha256"]
        assert sha(r["input_path"]) == r["input_sha256"]
        assert sha(alt["alternate_output"]) == alt["alternate_output_sha256"]
        sm, source = read_profile(r["result_path"])
        am, alternative = read_profile(alt["alternate_output"])
        assert source == alternative, name
        target_record = target_alt.get(name)
        target_path = target_record["profile_path"] if target_record else targets[name]["target_profile_path"]
        target_hash = target_record["profile_sha256"] if target_record else targets[name]["target_profile_sha256"]
        assert sha(target_path) == target_hash
        tm, target = read_profile(target_path)
        assert target == {transform(k): n for k,n in source.items()}, name
        differences = [(k, source.get(k, 0), target.get(k, 0)) for k in set(source) | set(target) if source.get(k, 0) != target.get(k, 0)]
        assert differences, name
        # Small numerical counts give compact, reproducible separating examples.
        k, count, target_count = min(differences, key=lambda x: (max(x[1], x[2]), min(x[1],x[2]), x[0]))
        results.append({"id": name, "complete_profile_inequality": True,
                        "independent_target_profile_matches_geometric_transform": True,
                        "alternate_generator_normalization_matches": True,
                        "edge_cycle_types": k[:5], "tail_image_order": k[5], "head_image_order": k[6],
                        "source_count": count, "actual_target_count": target_count,
                        "source_profile_sha256": sha(r["result_path"]),
                        "target_profile_sha256": target_hash,
                        "alternate_profile_sha256": sha(alt["alternate_output"])})
    controls = []
    for name in ("4_93", "5_100", "5_99"):
        p = BASE/"s5/regression_outputs"/(name+"_S5.tsv")
        _, profile = read_profile(p)
        assert profile == {transform(k): n for k,n in profile.items()}
        controls.append({"id": name, "symmetric": True, "profile_sha256": sha(p)})
    report = {"status": "complete", "verified_unequal_source_target_profiles": len(results),
              "same_full_profile_under_alternate_normalization": len(results),
              "known_positive_controls": controls, "results": results,
              "interpretation": "Exact finite numerical checks. Applying these as planar obstructions also uses the separately audited standard-rail construction and labeled-graph invariant argument."}
    (BASE/"root_checks/root_profile_verification.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"verified_cases": len(results), "positive_controls": len(controls), "all_checks_pass": True}))

if __name__ == "__main__":
    main()
