"""Read only endpoint references backed by fresh baseline path replays."""
import json
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[3]
AUDIT = PACKAGE / "scripts/audit"


def verified_endpoint_map(include_connections=True):
    baseline = json.loads((AUDIT / "verified_baseline.json").read_text())
    assert baseline.get("verified") is True
    bundle = baseline.get("endpoint_connections")
    assert isinstance(bundle, dict) and bundle.get("verified") is True
    assert bundle.get("candidate_count") == 712
    records = bundle.get("connections")
    assert isinstance(records, list) and len(records) == 712
    all_refs = bundle.get("endpoint_catalog_references")
    assert isinstance(all_refs, list) and len(all_refs) == 41
    refs_by_name = {r["name"]: r for r in all_refs}
    assert len(refs_by_name) == 41
    baseline_refs = {}
    used_endpoint_names = set()
    for record in records:
        name = record["name"]
        assert name not in baseline_refs
        refs = record["endpoint_references"]
        assert refs, name
        names = set()
        for ref in refs:
            endpoint_name = ref["name"]
            assert endpoint_name not in names
            names.add(endpoint_name)
            used_endpoint_names.add(endpoint_name)
            pinned = refs_by_name[endpoint_name]
            assert pinned["catalog_row_id"] == ref["catalog_row_id"]
            assert pinned["catalog_code"] == ref["catalog_code"]
            ids = ref["path"]["row_ids"]
            assert ids and ids[0] == record["normal_row_id"]
            assert ids[-1] == ref["catalog_row_id"]
            assert len(ids) == len(ref["path"]["moves"]) + 1
        baseline_refs[name] = {r["name"] for r in refs}
    assert bundle.get("endpoint_reference_count") == 41
    assert len(used_endpoint_names) == bundle.get("used_endpoint_reference_count") == 31
    all_by_candidate = {name: set(names) for name, names in baseline_refs.items()}
    if include_connections:
        connections = json.loads(
            (AUDIT / "missing_connections/verified_connections.json").read_text()
        )
        assert connections.get("verified") is True
        direct = {}
        for record in connections["recovered_endpoint_references_by_candidate"]:
            direct.setdefault(record["name"], set()).update(
                record.get("endpoint_reference_names", [record["endpoint_reference_name"]])
            )
        for name, refs in direct.items():
            # The selected 143 paths add independently replayed references;
            # preserve them even if their candidate is outside the 712-row
            # baseline normal-component inventory.
            all_by_candidate.setdefault(name, set()).update(refs)
    return {"baseline": baseline_refs, "all": all_by_candidate,
            "catalog_references": refs_by_name}


def refs_for(candidate_name, cached_names, mapping=None):
    mapping = verified_endpoint_map() if mapping is None else mapping
    baseline = mapping["baseline"].get(candidate_name, set())
    cached = set(cached_names)
    # The pinned component-name cache is checked only against the independent
    # 712-path baseline. Freshly replayed selected connection endpoints extend
    # that set and are returned as additional evidence.
    assert cached == baseline, (candidate_name, sorted(cached), sorted(baseline))
    return set(mapping["all"].get(candidate_name, baseline))


def verified_nondivisible_names():
    result = json.loads(
        (AUDIT / "invariant_products/verified_independent_divisibility.json").read_text()
    )
    source = AUDIT / "invariant_products/independent_divisibility.json"
    import hashlib
    h = hashlib.sha256()
    with source.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    assert result.get("verified") is True and result.get("input_sha256") == h.hexdigest()
    return set(result["names_by_criterion"]["nondivisible"])
