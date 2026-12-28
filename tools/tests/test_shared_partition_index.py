import csv, hashlib, json, socket, sqlite3, sys, tempfile, threading, unittest, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shared_partition_index as si


class SharedIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cat = self.root / "catalogue.tsv"
        self.clients = self.root / "clients.json"
        self.db = self.root / "index.sqlite"
        rows = [
            ("P", "A", "a", "1|+|0", "1|+|0"),
            ("P", "B", "b", "2|+|0", "2|+|0"),
            ("P", "C", "c", "3|+|0", "3|+|0"),
        ]
        with self.cat.open("w") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["partition", "component", "diagram_id", "gc", "orbit_gc"])
            w.writerows(rows)
        cfg = {
            "schema": si.SCHEMA,
            "clients": {
                "c1": {
                    "job_id": "j1",
                    "seed": 1,
                    "partition": "P",
                    "source_component": "A",
                    "source_gc": "1|+|0",
                    "target_component": "B",
                    "target_gc": "2|+|0",
                },
                "c2": {
                    "job_id": "j2",
                    "seed": 2,
                    "partition": "P",
                    "source_component": "B",
                    "source_gc": "2|+|0",
                    "target_component": "C",
                    "target_gc": "3|+|0",
                },
            },
        }
        self.clients.write_text(json.dumps(cfg))
        self.index = si.SharedIndex(self.cat, self.clients, self.db)
        self.token = "a" * 64
        self.handlers = []

    def tearDown(self):
        for t in self.handlers:
            t.join(timeout=2)
        try:
            self.index.db.commit()
            self.index.db.close()
        except sqlite3.ProgrammingError:
            pass
        self.tmp.cleanup()

    def connect(self, cid, job, seed):
        server_sock, client_sock = socket.socketpair()
        dummy = types.SimpleNamespace(index=self.index, token=self.token)

        def serve():
            try:
                si.Handler(server_sock, ("local", 0), dummy)
            finally:
                server_sock.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        s = client_sock
        f = s.makefile("rwb", buffering=0)

        def send(*x):
            f.write(("\t".join(map(str, x)) + "\n").encode())

        def read():
            return f.readline().decode().rstrip("\n").split("\t")

        send("HELLO", self.token, self.index.configuration_sha, cid, job, seed, "plane")
        self.assertEqual(read(), ["OK", si.PROTO, self.index.configuration_sha])
        for side, gc in [
            ("L", self.index.clients[cid]["source_gc"]),
            ("R", self.index.clients[cid]["target_gc"]),
        ]:
            send("ROOT", side, "-", "-", gc)
            self.assertEqual(read(), ["OK"])
        self.handlers.append(thread)
        return s, f, send, read

    def node(self, send, read, side, n, parent, move, gc, orbit):
        send("NODE", side, n, parent, move, gc, orbit)
        return read()

    def test_root_binding_is_only_binding_and_static_hit_has_zero_trace(self):
        self.index.db.execute(
            "INSERT INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
            (
                "CATALOGUE",
                "",
                "C",
                "duplicate",
                "-",
                "-",
                "4|+|0",
                "1|+|0",
                "P",
                "B",
                "4|+|0",
            ),
        )
        self.index.db.commit()
        s, f, send, read = self.connect("c1", "j1", 1)
        out = self.node(send, read, "L", "0", "-", "-", "1|+|0", "1|+|0")
        self.assertEqual(out[0], "HIT")
        self.assertEqual(out[1], "B")
        self.assertIn(out[2], ("2|+|0", "4|+|0"))
        self.assertEqual(out[4], "0")
        self.assertEqual(read(), ["END"])
        s.close()

    def test_same_component_excluded_other_component_included_even_same_side(self):
        # A's orbit is present in A and B; the own A entry is ignored and the B entry is returned.
        self.index.db.execute(
            "INSERT INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
            (
                "CATALOGUE",
                "",
                "C",
                "duplicate",
                "-",
                "-",
                "4|+|0",
                "1|+|0",
                "P",
                "B",
                "4|+|0",
            ),
        )
        self.index.db.commit()
        out = self.index.insert_node("c1", "j1", "L", "0", "-", "-", "1|+|0", "1|+|0")
        self.assertTrue(out["hit"])
        self.assertEqual(out["component"], "B")

    def test_different_partition_and_exterior_do_not_match(self):
        # A different partition can't match, even when caller supplies the same orbit label.
        self.index.db.execute(
            "INSERT INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
            (
                "CATALOGUE",
                "",
                "C",
                "x",
                "-",
                "-",
                "8|+|0",
                "9|+|0",
                "OTHER",
                "X",
                "8|+|0",
            ),
        )
        self.index.db.commit()
        self.index.insert_node("c1", "j1", "L", "0", "-", "-", "1|+|0", "1|+|0")
        out = self.index.insert_node(
            "c1", "j1", "L", "1", "0", "move", "7|+|0", "9|+|0"
        )
        self.assertFalse(out["hit"])
        # Exact orbit key includes the exterior. Different key stays inconclusive.
        out = self.index.insert_node(
            "c1", "j1", "L", "2", "0", "move", "7|+|1", "7|+|1"
        )
        self.assertFalse(out["hit"])

    def test_cross_client_dynamic_trace_and_batch_drains_after_hit(self):
        s1, f1, send1, read1 = self.connect("c1", "j1", 1)
        s2, f2, send2, read2 = self.connect("c2", "j2", 2)
        self.assertEqual(
            self.node(send1, read1, "L", "0", "-", "-", "1|+|0", "1|+|0"), ["OK"]
        )
        self.assertEqual(
            self.node(send1, read1, "R", "0", "-", "-", "2|+|0", "2|+|0"), ["OK"]
        )
        self.assertEqual(
            self.node(send2, read2, "L", "0", "-", "-", "2|+|0", "2|+|0"), ["OK"]
        )
        self.assertEqual(
            self.node(send2, read2, "R", "0", "-", "-", "3|+|0", "3|+|0"), ["OK"]
        )
        self.assertEqual(
            self.node(send1, read1, "L", "1", "0", "R1", "4|+|0", "9|+|0"), ["OK"]
        )
        send2("BATCH", "R", "2")
        send2("N", "1", "0", "R2", "5|+|0", "9|+|0")
        send2("N", "2", "0", "R3", "6|+|0", "8|+|0")
        hit = read2()
        self.assertEqual(hit[0], "HIT")
        self.assertEqual(hit[1], "A")
        self.assertEqual(hit[2], "1|+|0")
        self.assertEqual(hit[3], "4|+|0")
        self.assertEqual(int(hit[5]), 1)
        step = read2()
        self.assertEqual(step, ["STEP", "1|+|0", "R1", "4|+|0"])
        self.assertEqual(read2(), ["END"])
        self.assertTrue(
            self.index.db.execute(
                "SELECT 1 FROM nodes WHERE client_id='c2' AND node_id='2'"
            ).fetchone()
        )
        s1.close()
        s2.close()

    def test_bad_parent_and_changed_duplicate_are_rejected(self):
        with self.assertRaises(ValueError):
            self.index.insert_node("c1", "j1", "L", "1", "2", "move", "4|+|0", "4|+|0")
        self.index.insert_node("c1", "j1", "L", "0", "-", "-", "1|+|0", "1|+|0")
        with self.assertRaises(ValueError):
            self.index.insert_node("c1", "j1", "L", "0", "-", "-", "7|+|0", "1|+|0")

    def test_restart_replays_identical_nodes_and_rejects_wrong_config(self):
        self.index.insert_node("c1", "j1", "L", "0", "-", "-", "1|+|0", "1|+|0")
        self.index.insert_node("c1", "j1", "L", "1", "0", "move", "4|+|0", "2|+|0")
        self.index.db.commit()
        self.index.db.close()
        index = si.SharedIndex(self.cat, self.clients, self.db)
        out = index.insert_node("c1", "j1", "L", "1", "0", "move", "4|+|0", "2|+|0")
        self.assertTrue(out["hit"])
        index.db.close()
        config = json.loads(self.clients.read_text())
        config["clients"]["c1"]["seed"] = 3
        self.clients.write_text(json.dumps(config))
        with self.assertRaises(ValueError):
            si.SharedIndex(self.cat, self.clients, self.db)


if __name__ == "__main__":
    unittest.main()
