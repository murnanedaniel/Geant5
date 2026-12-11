"""Busy fraction of the node during each channel job (from node_samples.txt of its pack), against the CPU per
real-emission call, for the five channels."""
import json, bisect, collections, os, sys
root = sys.argv[1]; five = {"GF62.0", "GF63.0", "GF79.0", "GF80.0", "GF81.0"}
busy = {}
for pack in ("chunk25_ev6000", "chunk50_ev6000", "chunk200_ev6000"):
    T, B = [], []
    prev = None
    for l in open(os.path.join(root, pack, "node_samples.txt")):
        f = l.split(); t = float(f[0]); c = [int(x) for x in f[2:12]]
        if prev:
            dt = [a - b for a, b in zip(c, prev[1])]; tot = sum(dt)
            T.append(t); B.append((tot - dt[3] - dt[4]) / tot if tot else 0)
        prev = (t, c)
    busy[pack] = (T, B)
rows = []
for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.jsonl")):
    j = json.loads(l); ch = j["job"].split("/")[1].split("_")[0]
    if ch not in five or not j["calls"] or not j["wall"] or j["wall"] < 60: continue
    T, B = busy[j["pack"]]; t1 = j["mtime"]; t0 = t1 - j["wall"]
    i0, i1 = bisect.bisect_left(T, t0), bisect.bisect_right(T, t1)
    if i1 <= i0: continue
    b = sum(B[i0:i1]) / (i1 - i0)
    rows.append((j["pack"], b, j["t_reals"] / j["calls"], j["t_total"] / j["calls"], j["t_total"]))
bins = [(0, .5), (.5, .8), (.8, .95), (.95, 1.01)]
print("node busy during the job | jobs | CPU-weighted share of CPU | ms per real call | ms per call, all tasks")
for pack in ("chunk25_ev6000", "chunk50_ev6000", "chunk200_ev6000"):
    R = [r for r in rows if r[0] == pack]; tot = sum(r[4] for r in R)
    for lo, hi in bins:
        S = [r for r in R if lo <= r[1] < hi]
        if not S: continue
        w = sum(r[4] for r in S)
        print("%-16s %.2f-%.2f %4d %6.1f%% %7.2f %7.2f" % (pack, lo, hi, len(S), 100 * w / tot,
              1e3 * sum(r[2] * r[4] for r in S) / w, 1e3 * sum(r[3] * r[4] for r in S) / w))
