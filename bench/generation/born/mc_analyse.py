#!/usr/bin/env python3
"""Sums the counters of mc_count.py over all runs of a pack.

    mc_analyse.py <runs dir> <mc_count_sites.json> <pack json> <out.json> [generation node-ms per event, 16.9]

Shares are of the node CPU of the pack, applied to the official generation time per event.

Classes (mc_count.py): 1, 2 = key found at position 1 or 2 of the last 64 distinct keys (about what the existing Born
copies already find), 3-6 = found at positions 3-64, 7 = not found, 8 = CALCULATEDBORN set (no HELAS calls).
The time of classes 3-6 is the most a deeper cache keyed on the same inputs could save, before its own cost. Each process
file is a snapshot at its last write (every 2000 calls), so the last calls of each process are in no file.
"""
import collections, glob, json, os, re, sys, tarfile

runs, sites_path, pack_path, outp = sys.argv[1:5]
gen_ms = float(sys.argv[5]) if len(sys.argv) > 5 else 16.9
sites = {s["site"]: s for s in json.load(open(sites_path))}
pack = json.load(open(pack_path))
n = collections.defaultdict(collections.Counter)
t = collections.defaultdict(collections.Counter)
cpu = 0.0
files = 0
for tgz in sorted(glob.glob(os.path.join(runs, "run_*", "channel_logs.tgz"))):
    with tarfile.open(tgz) as tf:
        for m in tf.getmembers():
            if not re.search(r"g5bc_\d+_log\.txt$", m.name):
                continue
            files += 1
            lines = tf.extractfile(m).read().decode().strip().split("\n")
            cpu += float(lines[0].split()[2])
            for l in lines[1:]:
                s, c, k, sec = l.split()
                n[int(s)][int(c)] += int(k)
                t[int(s)][int(c)] += float(sec)
node_cpu = pack["node_cpu_s"]
node_ms = gen_ms
rows = []
for s in sorted(n):
    name = "%s:%d %s" % (sites[s]["file"], sites[s]["line"], sites[s]["routine"]) if s in sites else "other callers"
    rows.append({"site": s, "where": name, "calls": dict(n[s]), "seconds": {k: round(v, 3) for k, v in t[s].items()},
                 "deeper_repeat_s": round(sum(t[s][c] for c in (3, 4, 5, 6)), 3)})
tot_n = sum((n[s] for s in n), collections.Counter())
tot_t = sum((t[s] for s in n), collections.Counter())
deep = sum(tot_t[c] for c in (3, 4, 5, 6))
out = {"files": files, "cpu_s_of_processes_with_files": cpu, "node_cpu_s": node_cpu, "node_ms_per_event": node_ms,
       "calls": dict(tot_n), "seconds": dict(tot_t), "deeper_repeat_s": deep,
       "deeper_repeat_node_ms": deep / node_cpu * node_ms, "sites": rows}
json.dump(out, open(outp, "w"), indent=1)
print("counter files %d, CPU of their processes %.0f s, node CPU %.0f s" % (files, cpu, node_cpu))
for c in range(1, 9):
    print("class %d: %12d calls %10.1f s" % (c, tot_n[c], tot_t[c]))
print("time in SBORN_SPLITORDERS %.1f s = %.2f node-ms per event" % (sum(tot_t.values()),
                                                                     sum(tot_t.values()) / node_cpu * node_ms))
print("repeats at positions 3-64: %.1f s = %.2f node-ms per event (ceiling of a deeper cache)" % (
    deep, deep / node_cpu * node_ms))
for r in sorted(rows, key=lambda r: -sum(r["seconds"].values()))[:12]:
    print("%-55s %s" % (r["where"][:55], " ".join("%d:%d/%.0fs" % (c, r["calls"].get(c, 0), r["seconds"].get(c, 0))
                                                   for c in range(1, 9) if r["calls"].get(c))))
