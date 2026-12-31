"""Stage 2: run the counter on all requests. usage: hcount_run.py EXE REQUESTS_JSONL OUT_TSV WORKERS"""
import sys, json, subprocess, collections
from concurrent.futures import ThreadPoolExecutor
exe, req, out, workers = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
items = [json.loads(l) for l in open(req)]
assert all(i["ok"] for i in items)
order = sorted(range(len(items)), key=lambda i: -items[i]["seeds"])  # heavy ones spread first
chunks = [order[i::workers * 8] for i in range(workers * 8)]
def run(ch):
    z = subprocess.run([exe], input="".join(items[i]["request"] for i in ch), text=True, capture_output=True, check=True)
    vals = list(map(int, z.stdout.split())); assert len(vals) == len(ch)
    return list(zip(ch, vals))
counts = {}
with ThreadPoolExecutor(workers) as pool:
    for n, res in enumerate(pool.map(run, chunks)):
        counts.update(res); print("chunk", n + 1, "of", len(chunks), flush=True)
assert len(counts) == len(items)
per = collections.OrderedDict()
for i, it in enumerate(items):
    per.setdefault(it["id"], [None] * 8)[it["g"]] = counts[i]
with open(out, "w") as f:
    f.write("id\tI\t" + "\t".join("N_%d" % g for g in range(8)) + "\n")
    for k, v in per.items():
        assert None not in v
        f.write("%s\t%d\t%s\n" % (k, sum(v), "\t".join(map(str, v))))
print("records", len(per))
