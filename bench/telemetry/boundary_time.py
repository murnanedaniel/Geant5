#!/usr/bin/env python3
"""CPU time of the photon and neutron steps in one region, split into steps that end at a boundary and all others.

  python3 bench/telemetry/boundary_time.py HCal plugin_steps/w*.json

Input: the step pass of bench/jobs/profile_stack_node.sh. The time of a step is read from the cycle counter between two stepping actions, so
it has the cost of the counting itself in it. The boundary steps are the ones a slab walk could replace (docs/benchmarks/hcal_walk.md).
"""
import collections
import json
import sys

region, paths = sys.argv[1], sys.argv[2:]
events = cpu = 0
steps, time = collections.Counter(), collections.Counter()
for path in paths:
    d = json.load(open(path))
    events += d["n_events"]
    cpu += sum(e["cpu_s"] for e in d["events"])
    for r, q, pr, _bin, n, t, _l, _e in d["step_cells"]:
        if d["particles"][q] in ("gamma", "neutron") and region in d["regions"][r]:
            key = (d["particles"][q], "boundary" if d["processes"][pr] == "Transportation" else "other", d["regions"][r].split("|")[1])
            for k in (key, key[:2] + ("all",)):
                steps[k] += n
                time[k] += t / d["ticks_per_second"]
print("%d events, %.2f CPU s per event in the event loop" % (events, cpu / events))
print("%-8s %-9s %-12s %10s %10s %8s" % ("particle", "step", "material", "k steps/ev", "us/step", "% CPU"))
for k in sorted(steps):
    print("%-8s %-9s %-12s %10.1f %10.2f %8.2f" % (*k, steps[k] / events / 1e3, 1e6 * time[k] / steps[k], 100 * time[k] / cpu))
b = [k for k in steps if k[1:] == ("boundary", "all")]
print("boundary steps together: %.1f k per event, %.2f%% of the CPU time" % (sum(steps[k] for k in b) / events / 1e3, 100 * sum(time[k] for k in b) / cpu))
