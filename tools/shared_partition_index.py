#!/usr/bin/env python3
"""Authenticated local TCP index for exact diagram-orbit lookup by invariant partition."""
import argparse
import csv
import hashlib
import json
import os
import secrets
import socket
import socketserver
import sqlite3
import threading
from pathlib import Path

SCHEMA = "shared-partition-clients-v1"
PROTO = "shared-lookup-v1"
MAX_LINE = 1_048_576
MAX_STEPS = 100_000
BATCH_LIMIT = 4096


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def canon_json(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def valid_gc(s):
    if (
        not isinstance(s, str)
        or not s
        or "\t" in s
        or "\n" in s
        or "\r" in s
        or len(s) > 100_000
    ):
        return False
    p = s.split("|")
    return len(p) == 3 and (bool(p[0]) and bool(p[1]) and bool(p[2]) or s == "||0")


def normalize_gc(s):
    if not valid_gc(s):
        raise ValueError("invalid planar code")
    w, sg, e = s.split("|")
    ints = lambda x: ",".join(str(int(v)) for v in x.replace(",", " ").split())
    return ints(w) + "|" + sg.strip() + "|" + ints(e)


def write_status(path, obj):
    p = Path(path)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2) + "\n")
    tmp.replace(p)


class SharedIndex:
    def __init__(self, catalogue, clients_path, database):
        self.catalogue = Path(catalogue).resolve()
        self.clients_path = Path(clients_path).resolve()
        self.database = Path(database).resolve()
        self.catalogue_sha = sha(self.catalogue)
        self.clients_sha = sha(self.clients_path)
        clients = json.loads(self.clients_path.read_text())
        if clients.get("schema") != SCHEMA or not isinstance(
            clients.get("clients"), dict
        ):
            raise ValueError("invalid clients schema")
        self.clients = clients["clients"]
        self._validate_clients()
        self.configuration_sha = hashlib.sha256(
            canon_json(
                {
                    "schema": SCHEMA,
                    "catalogue_sha256": self.catalogue_sha,
                    "clients_sha256": self.clients_sha,
                }
            )
        ).hexdigest()
        self.db = sqlite3.connect(self.database, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA cache_size=-65536")
        self.db.execute("PRAGMA temp_store=MEMORY")
        self.lock = threading.RLock()
        self.pending_nodes = 0
        self._schema()
        self._pin_config()
        self._load_catalogue()
        self._validate_root_ownership()
        self.counters = {
            "connections": 0,
            "nodes": 0,
            "batches": 0,
            "hits": 0,
            "errors": 0,
        }

    def _validate_clients(self):
        for cid, v in self.clients.items():
            if not cid or not isinstance(v, dict):
                raise ValueError("invalid client entry")
            needed = (
                "job_id",
                "seed",
                "partition",
                "source_component",
                "source_gc",
                "target_component",
                "target_gc",
            )
            if any(k not in v for k in needed):
                raise ValueError(f"incomplete client {cid}")
            if v["source_component"] == v["target_component"]:
                raise ValueError(f"same-component job {cid}")
            if not valid_gc(v["source_gc"]) or not valid_gc(v["target_gc"]):
                raise ValueError(f"invalid root code {cid}")
            if not str(v["partition"]):
                raise ValueError(f"invalid partition {cid}")

    def _schema(self):
        self.db.executescript(
            """CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS nodes(client_id TEXT NOT NULL,job_id TEXT NOT NULL,side TEXT NOT NULL,node_id TEXT NOT NULL,parent_id TEXT NOT NULL,move TEXT NOT NULL,raw_gc TEXT NOT NULL,orbit_gc TEXT NOT NULL,partition_id TEXT NOT NULL,component TEXT NOT NULL,root_gc TEXT NOT NULL,static INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(client_id,job_id,side,node_id));
        CREATE INDEX IF NOT EXISTS nodes_lookup ON nodes(partition_id,orbit_gc,component);
        """
        )

    def _pin_config(self):
        old = self.db.execute(
            "SELECT value FROM meta WHERE key='configuration_sha256'"
        ).fetchone()
        if old and old[0] != self.configuration_sha:
            raise ValueError("database configuration pin mismatch")
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES('configuration_sha256',?)",
            (self.configuration_sha,),
        )
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES('catalogue_sha256',?)",
            (self.catalogue_sha,),
        )
        self.db.execute(
            "INSERT OR REPLACE INTO meta VALUES('clients_sha256',?)",
            (self.clients_sha,),
        )
        self.db.commit()

    def _load_catalogue(self):
        with self.lock:
            n = 0
            with self.catalogue.open(newline="") as f:
                rd = csv.DictReader(f, delimiter="\t")
                if rd.fieldnames != [
                    "partition",
                    "component",
                    "diagram_id",
                    "gc",
                    "orbit_gc",
                ]:
                    raise ValueError("enriched catalogue header mismatch")
                for row in rd:
                    if (
                        not valid_gc(row["gc"])
                        or not valid_gc(row["orbit_gc"])
                        or not row["partition"]
                        or not row["component"]
                        or not row["diagram_id"]
                    ):
                        raise ValueError("invalid catalogue row")
                    self.db.execute(
                        "INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
                        (
                            "CATALOGUE",
                            "",
                            "C",
                            row["diagram_id"],
                            "-",
                            "-",
                            normalize_gc(row["gc"]),
                            normalize_gc(row["orbit_gc"]),
                            row["partition"],
                            row["component"],
                            normalize_gc(row["gc"]),
                        ),
                    )
                    n += 1
            self.db.commit()
            self.counters_static = n

    def _validate_root_ownership(self):
        for cid, c in self.clients.items():
            for comp, gc in (
                (c["source_component"], c["source_gc"]),
                (c["target_component"], c["target_gc"]),
            ):
                if not self.db.execute(
                    "SELECT 1 FROM nodes WHERE static=1 AND partition_id=? AND component=? AND raw_gc=? LIMIT 1",
                    (c["partition"], comp, normalize_gc(gc)),
                ).fetchone():
                    raise ValueError(
                        f"client root is not an exact static catalogue member: {cid}/{comp}"
                    )

    def status(self):
        with self.lock:
            return {
                "schema": "shared-partition-index-status-v1",
                "configuration_sha256": self.configuration_sha,
                "catalogue_sha256": self.catalogue_sha,
                "clients_sha256": self.clients_sha,
                "client_count": len(self.clients),
                "counters": dict(self.counters),
                "static_catalogue_rows": self.counters_static,
            }

    def client(self, cid, job, seed, plane):
        if plane != "plane":
            raise ValueError("shared lookup supports planar jobs only")
        cfg = self.clients.get(cid)
        if cfg is None or cfg["job_id"] != job or int(cfg["seed"]) != int(seed):
            raise ValueError("client/job/seed not in frozen configuration")
        return cfg

    def root(self, cid, job, side, partition, component, gc):
        cfg = self.clients[cid]
        expected = (
            (cfg["partition"], cfg["source_component"], cfg["source_gc"])
            if side == "L"
            else (cfg["partition"], cfg["target_component"], cfg["target_gc"])
        )
        if (
            side not in ("L", "R")
            or partition not in ("-", expected[0])
            or component not in ("-", expected[1])
            or normalize_gc(gc) != normalize_gc(expected[2])
        ):
            raise ValueError("ROOT differs from frozen client endpoint")

    def insert_node(self, cid, job, side, node_id, parent, move, gc, orbit):
        with self.lock:
            return self._insert_node(cid, job, side, node_id, parent, move, gc, orbit)

    def _insert_node(self, cid, job, side, node_id, parent, move, gc, orbit):
        cfg = self.clients[cid]
        part = cfg["partition"]
        comp = cfg["source_component"] if side == "L" else cfg["target_component"]
        root = cfg["source_gc"] if side == "L" else cfg["target_gc"]
        if (
            side not in ("L", "R")
            or not node_id
            or len(node_id) > 128
            or not valid_gc(gc)
            or not valid_gc(orbit)
        ):
            raise ValueError("invalid node fields")
        gc = normalize_gc(gc)
        orbit = normalize_gc(orbit)
        try:
            nid = int(node_id)
        except ValueError:
            raise ValueError("node IDs must be integers")
        if str(nid) != node_id or nid < 0:
            raise ValueError("invalid node ID")
        if node_id == "0":
            if parent != "-" or move != "-" or normalize_gc(gc) != normalize_gc(root):
                raise ValueError("invalid root node")
        else:
            try:
                pid = int(parent)
            except ValueError:
                raise ValueError("parent IDs must be integers")
            if (
                parent == "-"
                or str(pid) != parent
                or pid < 0
                or pid >= nid
                or move in ("", "-")
                or "\t" in move
                or len(move) > 4096
            ):
                raise ValueError("invalid parent/move")
            if not self.db.execute(
                "SELECT 1 FROM nodes WHERE client_id=? AND job_id=? AND side=? AND node_id=?",
                (cid, job, side, parent),
            ).fetchone():
                raise ValueError("unknown parent node")
        key = (cid, job, side, node_id)
        prev = self.db.execute(
            "SELECT parent_id,move,raw_gc,orbit_gc,partition_id,component,root_gc FROM nodes WHERE client_id=? AND job_id=? AND side=? AND node_id=?",
            key,
        ).fetchone()
        val = (parent, move, gc, orbit, part, comp, root)
        if prev:
            if tuple(prev) != val:
                raise ValueError("repeated node changed immutable contents")
        else:
            self.db.execute(
                "INSERT INTO nodes(client_id,job_id,side,node_id,parent_id,move,raw_gc,orbit_gc,partition_id,component,root_gc,static) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)",
                (*key, *val),
            )
            self.counters["nodes"] += 1
            self.pending_nodes += 1
            if self.pending_nodes >= 512:
                self.db.commit()
                self.pending_nodes = 0
        # Query only after publication. Exclude only this node's own component.
        other = self.db.execute(
            """SELECT client_id,job_id,side,node_id,component,root_gc,raw_gc,static FROM nodes
            WHERE partition_id=? AND orbit_gc=? AND component<>? ORDER BY static DESC,client_id,job_id,node_id LIMIT 1""",
            (part, orbit, comp),
        ).fetchone()
        if other:
            trace = (
                [] if other[7] else self.trace(other[0], other[1], other[2], other[3])
            )
            self.counters["hits"] += 1
            return {
                "hit": True,
                "component": other[4],
                "root_gc": other[5],
                "terminal_gc": other[6],
                "query_node_id": node_id,
                "steps": trace,
            }
        return {"hit": False}

    def trace(self, cid, job, side, node_id):
        with self.lock:
            return self._trace(cid, job, side, node_id)

    def _trace(self, cid, job, side, node_id):
        out = []
        seen = set()
        cur = node_id
        while cur != "0":
            if cur in seen or len(out) >= MAX_STEPS:
                raise ValueError("invalid or overlong trace")
            seen.add(cur)
            row = self.db.execute(
                "SELECT parent_id,move,raw_gc FROM nodes WHERE client_id=? AND job_id=? AND side=? AND node_id=?",
                (cid, job, side, cur),
            ).fetchone()
            if not row:
                raise ValueError("broken stored trace")
            parent, move, gc = row
            prow = self.db.execute(
                "SELECT raw_gc FROM nodes WHERE client_id=? AND job_id=? AND side=? AND node_id=?",
                (cid, job, side, parent),
            ).fetchone()
            if not prow:
                raise ValueError("broken parent trace")
            out.append((prow[0], move, gc))
            cur = parent
        out.reverse()
        return out


class Handler(socketserver.StreamRequestHandler):
    def setup(self):
        super().setup()
        try:
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass

    def line(self):
        b = self.rfile.readline(MAX_LINE + 1)
        if not b:
            raise EOFError()
        if len(b) > MAX_LINE or not b.endswith(b"\n"):
            raise ValueError("invalid/oversized line")
        return b[:-1].decode("utf-8")

    def send(self, *fields):
        self.wfile.write(("\t".join(map(str, fields)) + "\n").encode())
        self.wfile.flush()

    def handle(self):
        idx = self.server.index
        cfg = None
        cid = job = None
        roots = set()
        try:
            f = self.line().split("\t")
            if len(f) != 7 or f[0] != "HELLO":
                raise ValueError("HELLO required")
            _, token, config, cid, job, seed, plane = f
            if (
                not secrets.compare_digest(token, self.server.token)
                or config != idx.configuration_sha
            ):
                raise ValueError("authentication/configuration mismatch")
            cfg = idx.client(cid, job, seed, plane)
            self.send("OK", PROTO, idx.configuration_sha)
            idx.counters["connections"] += 1
            while True:
                f = self.line().split("\t")
                if f[0] == "ROOT" and len(f) == 5:
                    _, side, part, comp, gc = f
                    idx.root(cid, job, side, part, comp, gc)
                    roots.add(side)
                    self.send("OK")
                    continue
                if f[0] == "NODE" and len(f) == 7:
                    if roots != {"L", "R"}:
                        raise ValueError(
                            "both roots must be bound before node publication"
                        )
                    _, side, node, parent, move, gc, orbit = f
                    res = idx.insert_node(cid, job, side, node, parent, move, gc, orbit)
                    if res["hit"]:
                        with idx.lock:
                            idx.db.commit()
                            idx.pending_nodes = 0
                        self._hit(res)
                        return
                    self.send("OK")
                    continue
                if f[0] == "BATCH" and len(f) == 3:
                    if roots != {"L", "R"}:
                        raise ValueError(
                            "both roots must be bound before node publication"
                        )
                    _, side, count = f
                    count = int(count)
                    if side not in ("L", "R") or count < 1 or count > BATCH_LIMIT:
                        raise ValueError("invalid batch size/side")
                    first_hit = None
                    with idx.lock:
                        idx.counters["batches"] += 1
                        try:
                            for _ in range(count):
                                z = self.line().split("\t")
                                if len(z) != 6 or z[0] != "N":
                                    raise ValueError("bad batch node")
                                res = idx.insert_node(cid, job, side, *z[1:])
                                if res["hit"] and first_hit is None:
                                    first_hit = res
                        except BaseException:
                            idx.db.rollback()
                            idx.pending_nodes = 0
                            raise
                        idx.db.commit()
                        idx.pending_nodes = 0
                    if first_hit:
                        self._hit(first_hit)
                        return
                    self.send("OK")
                    continue
                if f == ["STATUS"]:
                    self.send(
                        "STATUS",
                        json.dumps(idx.status(), sort_keys=True, separators=(",", ":")),
                    )
                    continue
                raise ValueError("unknown protocol message")
        except EOFError:
            return
        except (ValueError, KeyError, sqlite3.Error, UnicodeError) as e:
            idx.counters["errors"] += 1
            try:
                self.send("ERR", str(e).replace("\t", " ").replace("\n", " ")[:500])
            except OSError:
                pass

    def _hit(self, r):
        self.send(
            "HIT",
            r["component"],
            r["root_gc"],
            r["terminal_gc"],
            r["query_node_id"],
            len(r["steps"]),
        )
        for a, m, b in r["steps"]:
            self.send("STEP", a, m, b)
        self.send("END")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False
    block_on_close = True

    def __init__(self, addr, index, token):
        self.index = index
        self.token = token
        super().__init__(addr, Handler)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalogue", required=True, type=Path)
    p.add_argument("--clients", required=True, type=Path)
    p.add_argument("--database", required=True, type=Path)
    p.add_argument("--ready-file", required=True, type=Path)
    p.add_argument("--status-file", type=Path)
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args()
    index = SharedIndex(a.catalogue, a.clients, a.database)
    token = secrets.token_hex(32)
    with Server(("127.0.0.1", a.port), index, token) as srv:
        address, port = srv.server_address
        ready = a.ready_file
        ready.parent.mkdir(parents=True, exist_ok=True)
        ready.write_text(
            "schema\tshared-partition-endpoint-v1\naddress\t127.0.0.1\nport\t%d\ntoken\t%s\nconfiguration_sha256\t%s\npid\t%d\ncatalogue_sha256\t%s\n"
            % (port, token, index.configuration_sha, os.getpid(), index.catalogue_sha)
        )
        status = a.status_file or ready.with_name("server_status.json")
        write_status(status, {"status": "running", **index.status()})
        stop = threading.Event()

        def status_loop():
            while not stop.wait(1.0):
                write_status(status, {"status": "running", **index.status()})

        status_thread = threading.Thread(target=status_loop, daemon=True)
        status_thread.start()
        import signal

        def request_shutdown(signum, frame):
            threading.Thread(target=srv.shutdown, daemon=True).start()

        signal.signal(signal.SIGTERM, request_shutdown)
        try:
            srv.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
            stop.set()
            status_thread.join(timeout=2)
            with index.lock:
                index.db.commit()
                write_status(status, {"status": "stopped", **index.status()})
                index.db.close()


if __name__ == "__main__":
    main()
