#!/usr/bin/env python3
"""Instruction TLB and fetch-stall rates of a full node in the event loop (step 6 of bench/jobs/buildopt_role.sh).

    itlb_rates.py <itlb_<variant> dir>     (stat.csv, start_monotonic.txt and plugin/)

The per-second series of perf stat is cut to the seconds in which every process is in its event loop. The cycle share
assumes 7 cycles for a first-level miss served by the second level and 30 for a page walk; both are assumptions.
"""
import glob, json, sys, collections
d = sys.argv[1]
t0 = float(open(d + "/start_monotonic.txt").read())
b = [json.load(open(f)) for f in glob.glob(d + "/plugin/*.json")]
lo = max(x["first_begin_monotonic_s"] for x in b) - t0
hi = min(x["last_end_monotonic_s"] for x in b) - t0
c = collections.Counter(); run = collections.defaultdict(list)
for l in open(d + "/stat.csv"):
    f = l.strip().split(",")
    if len(f) < 6 or l.startswith("#"): continue
    t = float(f[0])
    if t - 1 < lo + 1 or t > hi - 1: continue
    try: v = float(f[1])
    except ValueError: continue
    c[f[3]] += v; run[f[3]].append(float(f[5]))
print("window %.1f-%.1f s" % (lo, hi), dict(c))
print({k: round(min(v), 1) for k, v in run.items()})
g = lambda k: next(v for n, v in c.items() if k in n)
i, cy = g("instructions"), g("cycles")
h, m = g("tlb_hit"), g("tlb_miss_l2_tlb_miss") if any("l2_tlb_miss" in k for k in c) else 0
print("IPC %.2f, L1 iTLB miss L2 hit per 1000 instr %.3f, walks per 1000 instr %.4f" % (i / cy, 1000 * h / i, 1000 * m / i))
print("cycle share at 7 cycles per L2 hit and 30 per walk: %.2f%% + %.2f%%" % (100 * 7 * h / cy, 100 * 30 * m / cy))
print("fetch stalled %.1f%%" % (100 * g("ic_fetch_stall") / cy))
