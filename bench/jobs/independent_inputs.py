#!/usr/bin/env python3
"""Pools of independent_inputs_node.sh (docs/benchmarks/independent_inputs.md).

  independent_inputs.py check <pool json> <same|indep>     the inputs and seeds of every process are those of the arm
  independent_inputs.py table <result dir> [<result dir> ...]   node time, its parts, and the spread between processes

Node time per event is split as in bench/jobs/retrain_summary.py: work (threads in events), idle (threads without an event at the end of the
loop of their process), start and exit, and wait (from the end of the mean process to the exit of the last one). The spread is that of the
wall times of the 16 processes. The work of process 0 is the same 1,024 events in both arms.
"""
import glob
import json
import os
import statistics as st
import sys


def check(path, arm):
    d = json.load(open(path))
    w = sorted(d["workers"], key=lambda x: x["tag"])
    assert len(w) == 16 and all(x["ok"] and x["events_done"] == 1024 for x in w), "16 processes with 1024 events each"
    assert [x["seed"] for x in w] == list(range(3001, 3017)), "seeds 3001 to 3016"
    first = [x["first_event"] for x in w]
    want = [0] * 16 if arm == "same" else [1024 * i for i in range(16)]
    assert first == want, "first events %s, not %s" % (first, want)
    assert d["layout"]["same_events"] is (arm == "same"), "same_events"
    print("inputs of %s: first events %s, seeds 3001 to 3016, 1024 events each" % (arm, first[:3] + ["..."] + first[-1:]))


def parts(path):
    d = json.load(open(path))
    p, w = d["pool"], sorted(d["workers"], key=lambda x: x["tag"])
    tag = os.path.basename(path)[5:-5]
    n = p["total_events"]
    ms = 1000.0 / n
    work = []
    for x in w:
        ev = json.load(open(os.path.join(os.path.dirname(path), "workers_" + tag, x["tag"] + ".json")))["events"]
        work.append(sum(e["cycle_wall_s"] for e in ev) / d["layout"]["threads"])
    loop = [x["loop_wall_s"] for x in w]
    wall = [x["wall_s"] for x in w]
    start = st.mean(x["startup_wall_s"] for x in w)
    stop = st.mean(x["exit_wall_s"] for x in w)
    return {"job": os.path.basename(os.path.dirname(path)), "pool": tag, "node": p["outer_wall_s"] * ms,
            "work": st.mean(work) * ms, "idle": (st.mean(loop) - st.mean(work)) * ms, "start_exit": (start + stop) * ms,
            "wait": (p["outer_wall_s"] - st.mean(loop) - start - stop) * ms,
            "sd_wall": 100 * st.stdev(wall) / st.mean(wall), "max_mean": 100 * (max(wall) / st.mean(wall) - 1),
            "sd_work": 100 * st.stdev(work) / st.mean(work), "work0": work[0] * 16 * ms, "cpu": p["cpu_s_per_event_loop"]}


def table(dirs):
    rows = [parts(f) for d in dirs for f in sorted(glob.glob(os.path.join(d, "pool_[0-9]_*_1024.json")))]
    cols = ["job", "pool", "node", "work", "idle", "start_exit", "wait", "sd_wall", "max_mean", "sd_work", "work0", "cpu"]
    print("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join(r[c] if isinstance(r[c], str) else "%.3f" % r[c] if c == "cpu" else "%.2f" % r[c] for c in cols) + " |")
    print()
    for j in sorted({r["job"] for r in rows}):
        a = {r["pool"].split("_")[1]: r for r in rows if r["job"] == j}
        if {"same", "indep"} <= set(a):
            s, i = a["same"], a["indep"]
            print("%s: indep - same: node %+.2f, work %+.2f, idle %+.2f, start and exit %+.2f, wait %+.2f node-ms per event; work of process 0 %+.2f" % (
                j, i["node"] - s["node"], i["work"] - s["work"], i["idle"] - s["idle"], i["start_exit"] - s["start_exit"], i["wait"] - s["wait"], i["work0"] - s["work0"]))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "check":
        try:
            check(sys.argv[2], sys.argv[3])
        except AssertionError as e:
            sys.exit("FAILED: %s" % e)
    elif len(sys.argv) >= 3 and sys.argv[1] == "table":
        table(sys.argv[2:])
    else:
        sys.exit(__doc__)
