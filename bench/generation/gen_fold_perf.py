#!/usr/bin/env python3
"""Counts per (program, object, function) from `perf script -F comm,time,ip,sym,dso --ns` of a packed node.

    perf script ... | gen_fold_perf.py --lo T --hi T --out counts.tsv

Times are those of the perf clock (CLOCK_MONOTONIC). Column 1 counts the samples in [lo, hi], the time in which every slot
generates parton events, column 2 all others. Node-local paths are cut to the subprocess directory.
"""
import argparse, collections, re, sys
ap = argparse.ArgumentParser(); ap.add_argument("--lo", type=float, required=True); ap.add_argument("--hi", type=float, required=True)
ap.add_argument("--out", required=True); a = ap.parse_args()
LINE = re.compile(r"^\s*(.*?)\s+(\d+\.\d+):\s+([0-9a-f]+)\s+(.*)\s\(([^()]*(?:\([^()]*\))?[^()]*)\)\s*$")
P = re.compile(r".*/SubProcesses/([^/]+)/(?:[^/]+/)?([^/]+)$")
c, bad, n = collections.defaultdict(lambda: [0, 0]), 0, 0
for l in sys.stdin:
    if not l.strip(): continue
    m = LINE.match(l)
    if not m: bad += 1; continue
    comm, t, _, sym, dso = m.groups(); n += 1
    p = P.match(dso); obj = p.group(1) + "/" + p.group(2) if p else dso.rsplit("/", 1)[-1]
    c[(comm, obj, sym.strip())][0 if a.lo <= float(t) <= a.hi else 1] += 1
with open(a.out, "w") as f:
    f.write("# samples=%d unparsed=%d window=%.1f s\n" % (n, bad, a.hi - a.lo))
    for k, v in sorted(c.items(), key=lambda x: -sum(x[1])): f.write("%d\t%d\t%s\n" % (v[0], v[1], "\t".join(k)))
if a.lo >= a.hi or not sum(v[0] for v in c.values()) or bad > 0.01 * n: sys.exit("no usable profile: window %.1f s, %d samples in it, %d of %d lines unparsed" % (a.hi - a.lo, sum(v[0] for v in c.values()), bad, n + bad))
print("samples %d, unparsed %d, in the window %d" % (n, bad, sum(v[0] for v in c.values())))
