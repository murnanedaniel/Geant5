#!/usr/bin/env python3
"""Where the node time of a packed generation node goes.

    gen_node_split.py <node dir> [--json out.json] [--png timeline.png] [--grid-quad N --grid-loop M]

<node dir> is the out dir of one gen_node.sh call ($PSCRATCH/geant5_gen/runs/<job>/<label>), with node.json,
node_samples.txt and run_<k>/{run.json, mg.log}. The run log has a time stamp on every line, and MadGraph writes
"Idle: a, Running: b, Completed: c" each time a channel job ends, so the number of channel jobs running in each
run is known at every moment.

Node time is split by what each slot (one run, <cores> threads) holds over time:
  staging           container start to MadGraph start (process copy and unpack)
  me_full           event generation with every core of the slot running a channel job
  me_tail           event generation with fewer channel jobs than cores (end of the run)
  collect           MadGraph combines the channel event files and writes the LHE file ("Collecting events")
  shower_prepare    shower set-up (compiling the MCatNLO driver for Pythia 8)
  shower            Pythia 8 shower and FxFx merging, one process
  finish            run end to container exit (HepMC copy, clean-up)
  slot_empty        no run in the slot (start of the job, between runs, after the last run)
The node-ms per event of each part is (slot-seconds / slots) / events out, so the parts add up to the node-ms
per event of gen_summary.py. A second split uses the busy threads: the threads used by channel jobs (sum of
Running over runs, capped at the slot size) and by showers (one thread each).

The run-log summary of MadLoop statistics counts the channel logs of the grid steps too (they are in the process
tarball), so the event-generation part is the run figure minus the figure of the grid build (--grid-quad,
--grid-loop; from Events/run_build/summary.txt of the process).
"""
import argparse
import glob
import json
import os
import re

ap = argparse.ArgumentParser()
ap.add_argument("node_dir")
ap.add_argument("--json")
ap.add_argument("--png")
ap.add_argument("--slots", type=int, help="runs side by side, when not 256 / cores")
ap.add_argument("--grid-quad", type=int)
ap.add_argument("--grid-loop", type=int)
a = ap.parse_args()

node = json.load(open(os.path.join(a.node_dir, "node.json")))
t0, t1 = node["t0"], node["t1"]
runs = []
for d in sorted(glob.glob(os.path.join(a.node_dir, "run_*")), key=lambda p: int(p.rsplit("_", 1)[1])):
    try:
        r = json.load(open(os.path.join(d, "run.json")))
    except (OSError, ValueError):
        continue
    r["dir"] = os.path.basename(d)
    run_steps, prep, quad, loop = [], None, None, None
    with open(os.path.join(d, "mg.log"), errors="replace") as f:
        for line in f:
            p = line.split(" ", 1)
            try:
                t = float(p[0])
            except ValueError:
                continue
            m = re.search(r"Idle:\s*(\d+),\s*Running:\s*(\d+),\s*Completed:\s*(\d+)", line)
            if m:
                run_steps.append((t, int(m.group(2)), int(m.group(1)), int(m.group(3))))
            elif "Compiling MCatNLO" in line and prep is None:
                prep = t
            m = re.search(r"Quadruple precision used:\s*(\d+)", line)
            if m:
                quad = int(m.group(1))
            m = re.search(r"Number of loop ME evaluations \(by MadLoop\):\s*(\d+)", line)
            if m:
                loop = int(m.group(1))
    r["steps"], r["prep"], r["quad"], r["loop"] = run_steps, prep, quad, loop
    runs.append(r)

ok = [r for r in runs if r.get("rc") == 0 and r.get("events_out")]
if not ok: raise SystemExit("no good run in " + a.node_dir)
cores = ok[0]["cores"]
if a.slots is not None and a.slots < 1: raise SystemExit("--slots must be positive")
slots = a.slots or 256 // cores
# The time of a failed run, or of a slot that was never used, would be counted as an empty slot.
side = max(sum(x["marks"]["me_start"] <= r["marks"]["me_start"] < x["marks"]["run_complete"] for x in ok) for r in ok)
if side != slots: raise SystemExit("%d runs side by side in the run logs, %d slots: give --slots" % (side, slots))
if len(ok) != len(runs) or len(ok) < slots:
    raise SystemExit("%d runs, %d of them good, %d slots: no split for a pack with failed runs or unused slots" % (len(runs), len(ok), slots))
n_out = sum(r["events_out"] for r in ok)


def intervals(r):
    """(start, end, part, threads) for one run."""
    m = r["marks"]
    out = [(r["t_start"], m["me_start"], "staging", 0)]
    st = r["steps"]
    # Running count is constant between two progress lines; before the first line all cores run.
    prev_t, prev_n = m["me_start"], cores
    for t, n, idle, comp in st:
        if t > m["me_end"]:
            break
        out.append((prev_t, t, "me_full" if prev_n >= cores else "me_tail", min(prev_n, cores)))
        prev_t, prev_n = t, n
    out.append((prev_t, m["me_end"], "me_full" if prev_n >= cores else "me_tail", min(prev_n, cores)))
    prep = r["prep"] if r["prep"] and m["me_end"] <= r["prep"] <= m["shower_start"] else m["shower_start"]
    out.append((m["me_end"], prep, "collect", 1))
    out.append((prep, m["shower_start"], "shower_prepare", 1))
    out.append((m["shower_start"], m["run_complete"], "shower", 1))
    out.append((m["run_complete"], r["t_end"], "finish", 1))
    return [x for x in out if x[1] > x[0]]


parts = ["staging", "me_full", "me_tail", "collect", "shower_prepare", "shower", "finish", "slot_empty"]
slot_s = {p: 0.0 for p in parts}
thread_s = {p: 0.0 for p in parts}
events = []  # for the timeline: (t, +threads / -threads, part)
for r in ok:
    for s, e, p, th in intervals(r):
        slot_s[p] += e - s
        thread_s[p] += (e - s) * th
        events.append((s, e, p, th))
slot_s["slot_empty"] = slots * (t1 - t0) - sum(slot_s[p] for p in parts if p != "slot_empty")
node_s = {p: slot_s[p] / slots for p in parts}
nms = {p: round(1000.0 * node_s[p] / n_out, 2) for p in parts}
total_nms = round(1000.0 * (t1 - t0) / n_out, 2)

# Tail of each run: time from the first moment fewer than <cores> channel jobs run to the end of generation,
# and the number of channel jobs left at that moment.
tails = []
for r in ok:
    m = r["marks"]
    first = next(((t, n, idle) for t, n, idle, c in r["steps"] if n < cores and t <= m["me_end"]), None)
    if first:
        tails.append({"run": r["dir"], "tail_s": round(m["me_end"] - first[0], 1),
                      "me_s": round(m["me_end"] - m["me_start"], 1),
                      "jobs_total": r["steps"][0][1] + r["steps"][0][2] + r["steps"][0][3] if r["steps"] else None})

# Busy-thread timeline on a 60 s grid.
grid = []
t = t0
while t < t1:
    row = {p: 0.0 for p in parts if p != "slot_empty"}
    for s, e, p, th in events:
        ov = min(e, t + 60) - max(s, t)
        if ov > 0:
            row[p] += th * ov / 60.0
    grid.append((round(t - t0, 1), {k: round(v, 2) for k, v in row.items()}))
    t += 60

res = {
    "node_dir": a.node_dir, "slots": slots, "cores_per_slot": cores, "runs": len(ok), "events_out": n_out,
    "wall_s": round(t1 - t0, 1), "node_ms_per_event": total_nms,
    "node_ms_per_event_by_part": nms,
    "share_by_part": {p: round(node_s[p] / (t1 - t0), 4) for p in parts},
    "thread_seconds_by_part": {p: round(v) for p, v in thread_s.items()},
    "threads_busy_note": "channel jobs and showers running, from the run logs; more than 256 when the slots ask for more than the node has",
    "threads_busy_mean": round(sum(thread_s.values()) / (t1 - t0), 1),
    "tail": {"runs": len(tails),
             "tail_s_mean": round(sum(x["tail_s"] for x in tails) / len(tails), 1) if tails else None,
             "tail_s_max": max((x["tail_s"] for x in tails), default=None),
             "per_run": tails},
    "timeline_60s": grid,
}
q = [r["quad"] for r in ok if r["quad"] is not None]
lp = [r["loop"] for r in ok if r["loop"] is not None]
if q and lp:
    res["madloop_run_summary"] = {"runs": len(q), "quad_mean": round(sum(q) / len(q), 1),
                                  "loop_mean": round(sum(lp) / len(lp), 1)}
    if a.grid_quad is not None and a.grid_loop is not None:
        eq = [x - a.grid_quad for x in q]
        el = [x - a.grid_loop for x in lp]
        res["madloop_event_generation"] = {
            "quad_per_run_mean": round(sum(eq) / len(eq), 1), "quad_per_run_min": min(eq), "quad_per_run_max": max(eq),
            "loop_per_run_mean": round(sum(el) / len(el), 1),
            "quad_fraction": round(sum(eq) / sum(el), 5),
            "quad_per_event_out": round(sum(eq) / n_out, 4)}
if a.json:
    json.dump(res, open(a.json, "w"), indent=1)
if a.png:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = [g[0] / 3600.0 for g in grid]
    show = ["staging", "me_full", "me_tail", "collect", "shower_prepare", "shower", "finish"]
    ys = [[g[1][p] for g in grid] for p in show]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.stackplot(xs, ys, labels=show, step="post")
    ax.axhline(256, color="k", lw=0.8)
    ax.set_xlabel("hours since job start")
    ax.set_ylabel("threads in use (from the run logs)")
    ax.legend(loc="upper right", fontsize=7, ncol=2)
    ax.set_title(os.path.basename(a.node_dir.rstrip("/")))
    fig.tight_layout()
    fig.savefig(a.png, dpi=130)
print(json.dumps({k: v for k, v in res.items() if k not in ("timeline_60s",) and k != "tail"}, indent=1))
print(json.dumps({k: v for k, v in res["tail"].items() if k != "per_run"}))
