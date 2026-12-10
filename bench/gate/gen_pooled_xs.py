#!/usr/bin/env python3
"""FxFx cross-section of all runs of the image builds together, against the Release 1 runs.

    gen_pooled_xs.py --r1-xs FILE --build NAME PACK_DIR... [--build NAME PACK_DIR...] [--result out.json]

Printed values are scaled to 17,500 requested events (bench/gate/gen_per_run.py). Runs weigh by their requested events. Two
runs of one seed share part of their parton events, so a build counts every seed once, with its largest run (the first
pack given wins a tie). Over the builds, the runs of one seed are one cluster in the error.
"""
import argparse, glob, json, math
import numpy as np
ap = argparse.ArgumentParser(); ap.add_argument("--r1-xs", required=True); ap.add_argument("--build", action="append", nargs="+", required=True); ap.add_argument("--result")
a = ap.parse_args(); r1 = np.loadtxt(a.r1_xs); m1, s1 = r1.mean(), r1.std(ddof=1) / math.sqrt(len(r1))
def mean(rows):
    """rows (seed, weight, value): weighted mean, error from clusters of equal seed."""
    s, w, v = map(np.array, zip(*rows)); m = (w * v).sum() / w.sum(); g = {}
    for i, e in zip(s, w * (v - m)): g[i] = g.get(i, 0) + e
    n = len(g); return m, math.sqrt(sum(x * x for x in g.values()) * n / (n - 1)) / w.sum(), n
out = {"release1": {"runs": len(r1), "xs": m1, "se": s1}, "samples": {}}; every, full = [], []
def put(name, rows):
    m, s, n = mean(rows); d = m / m1 - 1; e = m / m1 * math.hypot(s / m, s1 / m1)
    out["samples"][name] = {"runs": len(rows), "seeds": n, "requested_events": int(sum(x[1] for x in rows)), "xs": round(m, 6), "se": round(s, 6),
                            "diff_percent": round(100 * d, 3), "diff_se_percent": round(100 * e, 3), "z": round(d / e, 2)}
    print("%-34s %3d runs %3d seeds %9d requested  %.5f +- %.5f  %+.2f%% +- %.2f%%  %+.2f" % (name, len(rows), n, sum(x[1] for x in rows), m, s, 100 * d, 100 * e, d / e))
for name, *packs in a.build:
    best = {}
    for p in packs:
        for f in glob.glob(p + "/run_*/run.json"):
            j = json.load(open(f))
            if j["rc"] or not j["fxfx_xs_pb_as_printed"]: continue
            n = j["events_requested"]
            if j["seed"] not in best or n > best[j["seed"]][1]: best[j["seed"]] = (j["seed"], n, j["fxfx_xs_pb_as_printed"][0] * n / 17500)
    rows = list(best.values()); put(name, rows); put(name + ", 17,500 only", [x for x in rows if x[1] == 17500]); every += rows; full += [x for x in rows if x[1] == 17500]
put("all builds", every); put("all builds, 17,500 only", full)
if a.result: json.dump(out, open(a.result, "w"), indent=1)
