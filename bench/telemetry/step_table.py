#!/usr/bin/env python3
"""Steps per event and share of the stepping time by particle, subdetector and step-limiting process.

  python3 bench/telemetry/step_table.py plugin_steps/w*.json [--top 40] [--csv steps.csv]
"""
import argparse
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import costmap as cm  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("files", nargs="+")
ap.add_argument("--top", type=int, default=40)
ap.add_argument("--csv")
a = ap.parse_args()
steps, ticks, ev = collections.Counter(), collections.Counter(), 0
for p in a.files:
    d = json.load(open(p))
    ev += d["n_events"]
    for r, q, pr, _e, n, t, _l, _d in d["step_cells"]:
        k = (cm.particle_group(d["particles"][q]), cm.subdetector(d["regions"][r]), cm.process_group(d["processes"][pr]))
        steps[k] += n
        ticks[k] += t
S, T = sum(steps.values()), sum(ticks.values())
print("%d events, %.3f million steps per event" % (ev, S / ev / 1e6))
for title, idx in (("particle", (0,)), ("subdetector", (1,)), ("process", (2,)), ("particle, process", (0, 2)), ("particle, subdetector, process", (0, 1, 2))):
    n, t = collections.Counter(), collections.Counter()
    for k in steps:
        g = tuple(k[i] for i in idx)
        n[g] += steps[k]
        t[g] += ticks[k]
    print("\nby %s: thousand steps per event, share of steps, share of stepping time" % title)
    for g, _ in n.most_common(a.top if len(idx) > 1 else 14):
        print("%9.1f %6.2f%% %6.2f%%  %s" % (n[g] / ev / 1e3, 100 * n[g] / S, 100 * t[g] / T, " | ".join(g)))
if a.csv:
    with open(a.csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["particle", "subdetector", "process", "steps_per_event", "share_of_steps", "share_of_stepping_time"])
        for k, n in steps.most_common():
            w.writerow([*k, "%.2f" % (n / ev), "%.6f" % (n / S), "%.6f" % (ticks[k] / T)])
