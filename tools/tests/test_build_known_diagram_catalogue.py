import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_known_diagram_catalogue", TOOLS / "build_known_diagram_catalogue.py"
)
builder = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = builder
SPEC.loader.exec_module(builder)


def pack_string(value):
    data = value.encode()
    return len(data).to_bytes(8, "little") + data


def checkpoint_bytes(records, settings="involution=true\nmax_crossings=6"):
    data = bytearray(builder.MAGIC)
    data += pack_string("source\tinput\n")
    data += pack_string(settings)
    data += (17).to_bytes(8, "little")
    data += (2).to_bytes(8, "little")
    data += len(records).to_bytes(8, "little")
    for record in records:
        for field in record:
            data += pack_string(field)
    return bytes(data)


def record(gc, partition, status="unresolved", diagnostic="", target="", affine=""):
    return (gc, partition, status, diagnostic, target, affine)


def component(class_id, leader, status, partition, members, anchor, representative):
    return "\t".join(
        [
            str(class_id),
            str(leader),
            status,
            "0",
            partition,
            ",".join(map(str, members)),
            str(anchor),
            "source",
            representative.replace("\t", "\\t"),
            "0",
            "",
        ]
    )


def history(*codes):
    encoded = sorted(code.encode().hex() for code in codes)
    return "diagnostic=preserve; consolidated_target_history_v1=" + ",".join(encoded)


def fake_gauss_connect(path):
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import csv,sys\n"
        "src,dst=sys.argv[2],sys.argv[3]\n"
        "with open(src,newline='') as f: rows=list(csv.DictReader(f,delimiter='\\t'))\n"
        "with open(dst,'w',newline='') as f:\n"
        " w=csv.writer(f,delimiter='\\t',lineterminator='\\n'); w.writerow(['partition','component','diagram_id','gc','orbit_gc'])\n"
        " for r in rows: w.writerow([r['partition'],r['component'],r['diagram_id'],r['gc'],r['gc']])\n"
    )
    path.chmod(0o755)
    return path


def invoke(tmp_path, records, consolidation_text):
    checkpoint = tmp_path / "snapshot.checkpoint"
    checkpoint.write_bytes(checkpoint_bytes(records))
    consolidation = tmp_path / "snapshot.consolidation.tsv"
    consolidation.write_text(consolidation_text)
    binary = fake_gauss_connect(tmp_path / "gauss_connect")
    raw = tmp_path / "known.tsv"
    enriched = tmp_path / "known.orbits.tsv"
    provenance = tmp_path / "known.provenance.json"
    builder.main(
        [
            "--checkpoint",
            str(checkpoint),
            "--consolidation",
            str(consolidation),
            "--gauss-connect",
            str(binary),
            "--raw-output",
            str(raw),
            "--output",
            str(enriched),
            "--provenance",
            str(provenance),
        ]
    )
    with raw.open(newline="") as stream:
        raw_rows = list(csv.DictReader(stream, delimiter="\t"))
    with enriched.open(newline="") as stream:
        enriched_rows = list(csv.DictReader(stream, delimiter="\t"))
    return raw_rows, enriched_rows, provenance


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_headerless_zero_row_snapshot_emits_empty_catalogue(self):
        raw, enriched, provenance = invoke(self.root, [], "#classes=0\n#source_rows=0\n")
        self.assertEqual(raw, [])
        self.assertEqual(enriched, [])
        self.assertTrue(provenance.exists())
        self.assertIn("partition\tcomponent\tdiagram_id\tgc\n", (self.root / "known.tsv").read_text())
        self.assertIn("orbit_gc", (self.root / "known.orbits.tsv").read_text().splitlines()[0])

    def test_includes_nonrepresentative_sources_targets_history_and_composites(self):
        empty = "empty_diagram"
        gc_a = "-1 2 1 -2\t++\t0 2 3"
        gc_b = "-1 2 -2 1\t--\t2"
        gc_c = "-1 2 3 1 -2 -3\t+++\t0 3"
        gc_d = "-1 2 -2 3 4 1 -4 -3\t++++\t1 5"
        gc_e = "-1 2 3 -2 -3 1\t-+-\t0 4"
        records = [
            record(gc_a, "P", "candidate_prime", history(gc_b), gc_b, "sig"),
            record(empty, "P", "unresolved", history(gc_e), "", "sig"),
            record(gc_c, "P", "composite", history(gc_d), gc_d, "sig"),
            record(gc_d, "Q", "prime", "", "", "other"),
        ]
        table = "\n".join(
            [
                "\t".join(builder.CONSOLIDATION_HEADER),
                component(1, 1, "candidate_prime", "P", [1, 2], 1, gc_a),
                component(2, 3, "composite", "P", [3], 3, gc_c),
                component(3, 4, "prime", "Q", [4], 4, gc_d),
                "#imported_separation_edges",
                "left_row\tright_row\tleft_class_leader\tright_class_leader\tevidence_id",
                "1\t2\t1\t2\tproof",
                "",
            ]
        )
        raw, enriched, provenance_path = invoke(self.root, records, table)
        self.assertEqual(len(raw), 10)
        self.assertEqual(len(enriched), 10)
        self.assertEqual({row["component"] for row in raw}, {"class:1", "class:2"})
        self.assertTrue(any(row["diagram_id"] == "class-1-row-2-source" for row in raw))
        self.assertTrue(any(row["diagram_id"] == "class-1-row-1-target" for row in raw))
        self.assertTrue(any(row["diagram_id"].endswith("history-1") for row in raw))
        self.assertTrue(any(row["diagram_id"] == "class-1-representative-row-1" for row in raw))
        self.assertTrue(any(row["component"] == "class:2" for row in raw))
        self.assertTrue(all(row["component"] != "class:3" for row in raw))
        provenance = __import__("json").loads(provenance_path.read_text())
        self.assertEqual(provenance["candidate_partition_count"], 1)
        self.assertEqual(provenance["included_component_count"], 2)
        self.assertEqual(provenance["component_ids"]["classes"][1]["status"], "composite")

    def test_rejects_duplicate_component_ownership_and_partition_mismatch(self):
        rows = [builder.Record(*record("empty_diagram", "P"))]
        duplicate = "\n".join(
            [
                "\t".join(builder.CONSOLIDATION_HEADER),
                component(1, 1, "candidate_prime", "P", [1], 1, "empty_diagram"),
                component(2, 1, "composite", "P", [1], 1, "empty_diagram"),
            ]
        )
        consolidation_path = self.root / "duplicate.tsv"
        consolidation_path.write_text(duplicate)
        with self.assertRaisesRegex(ValueError, "owned by multiple classes"):
            builder.parse_consolidation(consolidation_path)

        mismatch = "\n".join(
            [
                "\t".join(builder.CONSOLIDATION_HEADER),
                component(1, 1, "candidate_prime", "other-partition", [1], 1, "empty_diagram"),
            ]
        )
        consolidation_path.write_text(mismatch)
        components, _ = builder.parse_consolidation(consolidation_path)
        with self.assertRaisesRegex(ValueError, "partition differs"):
            builder.raw_rows(rows, components)

    def test_rejects_bad_settings_and_bad_history(self):
        with self.assertRaisesRegex(ValueError, "all-eight"):
            builder.ensure_planar_settings("metadata\ninvolution=true")
        with self.assertRaisesRegex(ValueError, "saved-history"):
            builder.history_codes("consolidated_target_history_v2=bad")


if __name__ == "__main__":
    unittest.main()
