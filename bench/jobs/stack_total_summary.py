#!/usr/bin/env python3
"""Node time and CPU time of the pools of stack_total_node.sh, and the ratios of the two sides.

  stack_total_summary.py <pool_N_ref.json> <pool_N_all.json> ...

Node time with start-up, exit and the wait for the last process (the ledger), node time in the event loop, CPU time per event of the whole
process and of the event loop. Ratios are given for each directory (one node) and for the mean of all pools.
"""
import json
import os
import sys

KEYS = ("node_ms_outer", "node_ms_loop", "cpu_s_total", "cpu_s_loop")


def read(path):
    p = json.load(open(path))["pool"]
    if p["all_ok"] is not True:
        sys.exit("%s: a worker failed" % path)
    return {"events": p["total_events"], "rss_gib": p["peak_sum_worker_rss_gb"], "node_ms_outer": 3.6e6 / p["events_per_node_hour_outer"],
            "node_ms_loop": p["node_ms_per_event_steady"], "cpu_s_total": p["cpu_s_per_event_total"], "cpu_s_loop": p["cpu_s_per_event_loop"]}


def mean(rows, key):
    return sum(r[key] for r in rows) / len(rows)


groups = {}
print("%-44s %7s" % ("pool", "events") + "".join("%15s" % k for k in KEYS) + "%9s" % "rss_gib")
for path in sys.argv[1:]:
    side = os.path.basename(path).rsplit("_", 1)[1].split(".")[0]
    if side not in ("ref", "all"):
        sys.exit("%s: the side is not in the file name" % path)
    r = read(path)
    for g in (os.path.dirname(os.path.abspath(path)), "all nodes"):
        groups.setdefault(g, {"ref": [], "all": []})[side].append(r)
    print("%-44s %7d" % (path[-44:], r["events"]) + "".join("%15.3f" % r[k] for k in KEYS) + "%9.1f" % r["rss_gib"])
if len({r["events"] for s in groups["all nodes"].values() for r in s}) > 1:
    sys.exit("the pools have different numbers of events")
for g, s in groups.items():
    if s["ref"] and s["all"]:
        print("%-44s %7s" % ("all/ref " + g[-36:], "%d+%d" % (len(s["ref"]), len(s["all"]))) + "".join("%15.4f" % (mean(s["all"], k) / mean(s["ref"], k)) for k in KEYS))
