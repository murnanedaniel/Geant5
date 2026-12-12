#!/usr/bin/env python3
"""Replay the measured per-unit times of a chain (stage.py results) in a schedule without barriers between stages.

    pipeline_replay.py <dir> <prefix> [--switch 0 10]      e.g. results/chain-window-2026-12-10/62972053 new

Option A of docs/benchmarks/stage_overheads_design.md: run r starts tracking after the median start-up of the tracking
stage, then runs Pandora and the tables directly after, each taking its measured process time, plus <switch> seconds per
change of step. Packaging chunk k (1,000 events) starts when the runs that hold its events are done, takes the median
start-up of packaging, its measured process time and the median container end. Option B's upper limit: the Pandora stage
with every unit at the median process time. Assumes 64 runs of 1,024 events and that times do not change when stages mix.
"""
import argparse
import json
import statistics as st


def load(p):
    r = json.load(open(p))
    u = sorted(r["per_unit"], key=lambda x: int(x["unit"]))
    if not all(x.get("rc") == 0 and x.get("rc_container") == 0 for x in u):
        raise SystemExit("%s: a unit did not end well" % p)
    return u, min(x["container_start"] for x in u), max(x["container_end"] for x in u), r["events_total"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("prefix")
    ap.add_argument("--switch", type=float, nargs="+", default=[0.0, 10.0])
    a = ap.parse_args()
    S = {s: load("%s/%s_%s.json" % (a.dir, a.prefix, s)) for s in ("digi", "pandora", "tables", "package")}
    ev = S["digi"][3]
    nm = lambda sec: sec * 1000.0 / ev
    outer = sum(t1 - t0 for _, t0, t1, _ in S.values())
    run = {s: [x["end"] - x["start"] for x in S[s][0]] for s in S}
    start = {s: st.median([x["start"] - S[s][1] for x in S[s][0]]) for s in S}
    end = {s: st.median([x["container_end"] - x["end"] for x in S[s][0]]) for s in S}
    nrun, per_run = len(run["digi"]), ev // len(run["digi"])
    if not (len(run["pandora"]) == len(run["tables"]) == nrun):
        raise SystemExit("stages with different numbers of runs")
    for sw in a.switch:
        done = [start["digi"] + run["digi"][r] + run["pandora"][r] + run["tables"][r] + 2 * sw for r in range(nrun)]
        fin = []
        for k, pk in enumerate(run["package"]):
            lo, hi = (1000 * k) // per_run, min(nrun - 1, (1000 * k + 999) // per_run)
            fin.append(max(done[lo:hi + 1]) + start["package"] + pk + end["package"])
        print("A, %g s per switch: runs done median %.0f s, last %.0f s; chain end %.0f s; saved %.2f node-ms of %.2f"
              % (sw, st.median(done), max(done), max(fin), nm(outer - max(fin)), nm(outer)))
    p = S["pandora"]
    print("B upper limit: %.2f node-ms" % nm(p[2] - p[1] - (start["pandora"] + st.median(run["pandora"]) + end["pandora"])))


if __name__ == "__main__":
    main()
