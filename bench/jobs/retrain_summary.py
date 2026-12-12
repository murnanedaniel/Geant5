#!/usr/bin/env python3
"""Tables of retrain_node.sh: where the node time of every pool goes, and each arm against base.

  python3 bench/jobs/retrain_summary.py <result dir> [<result dir> ...] [--screen]

Every pool (pool_<n>_<arm>_<events>.json, or pool_s<n>_<arm>.json with --screen) needs its workers_<tag>/ directory. Node time per event is split into
work (time of the threads in events), idle (threads without an event at the end of the loop), start and exit, and the wait for the last process.
"""
import argparse
import glob
import json
import math
import os
import re


def read(path):
    d = json.load(open(path))
    p, w = d["pool"], d["workers"]
    tag = os.path.basename(path)[5:-5]
    m = re.fullmatch(r"s?(\d+)_([a-z]+)(?:_(\d+))?(?:_(\d+x\d+))?", tag)
    ms = 1000.0 / p["total_events"]
    loop = sum(x["loop_wall_s"] for x in w) / len(w)
    files = sorted(glob.glob(os.path.join(os.path.dirname(path), "workers_" + tag, "*.json")))
    assert len(files) == len(w) and p["all_ok"], path
    work, last = 0.0, []
    for f in files:
        events = json.load(open(f))["events"]
        work += sum(e["cycle_wall_s"] for e in events) / d["layout"]["threads"] / len(files)
        last.append(events[-1]["rss_kb"] / 1048576.0)
    start, stop = (sum(x[k] for x in w) / len(w) for k in ("startup_wall_s", "exit_wall_s"))
    return {"dir": os.path.basename(os.path.dirname(path)), "n": int(m[1]), "arm": m[2], "layout": m[4] or "16x16", "events": d["layout"]["events_per_proc"], "node": p["outer_wall_s"] * ms,
            "loop": loop * ms, "work": work * ms, "idle": (loop - work) * ms, "start": start * ms, "exit": stop * ms,
            "wait": (p["outer_wall_s"] - loop - start - stop) * ms, "cpu": p["cpu_s_per_event_loop"], "rss": p["peak_sum_worker_rss_gb"], "node_gb": p["peak_node_used_gb"],
            "rss_end": sum(last) / len(last), "start_s": start, "exit_s": stop, "wall_min": p["outer_wall_s"] / 60.0, "mb": p["output_mb_per_event"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--screen", action="store_true")
    a = ap.parse_args()
    rows = []
    for d in a.dirs:
        found = glob.glob(os.path.join(d, "pool_s[0-9]*_*.json" if a.screen else "pool_[0-9]*_*.json"))
        if not found:
            raise SystemExit("no pools in " + d)
        rows += [read(f) for f in found]
    rows.sort(key=lambda r: (r["dir"], r["n"]))
    cols = ["dir", "n", "arm", "layout", "events", "node", "loop", "work", "idle", "start", "exit", "wait", "cpu", "rss", "node_gb", "rss_end", "wall_min", "mb"]
    print("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
    for r in rows:
        print("| " + " | ".join("%.3f" % r[c] if c == "cpu" else "%.2f" % r[c] if isinstance(r[c], float) else str(r[c]) for c in cols) + " |")
    print("\n| directory | arm | events per process | pools | node time against base | CPU time of the loop against base |\n|---|---|---|---|---|---|")
    for d in sorted({r["dir"] for r in rows}):
        for arm, n in sorted({(r["arm"], r["events"]) for r in rows if r["dir"] == d}):
            mine = [r for r in rows if (r["dir"], r["arm"], r["events"]) == (d, arm, n)]
            base = [r for r in rows if r["dir"] == d and r["arm"] == "base" and r["events"] == min(x["events"] for x in rows)]
            if not base:
                print("| %s | %s | %d | %d | no base pool | no base pool |" % (d, arm, n, len(mine)))
                continue
            out = []
            for k in ("node", "cpu"):
                x, y = [r[k] for r in mine], [r[k] for r in base]
                mx, my = sum(x) / len(x), sum(y) / len(y)
                # Error of the ratio from the scatter of the pools of each arm, if both have several.
                e = math.sqrt(sum(sum((v - m) ** 2 for v in z) / (len(z) - 1) / len(z) / m ** 2 for z, m in ((x, mx), (y, my)))) if min(len(x), len(y)) > 1 else None
                out.append("%+.2f%%%s" % (100 * (mx / my - 1), "" if e is None else " (%.2f)" % (100 * e * mx / my)))
            print("| %s | %s | %d | %d | %s | %s |" % (d, arm, n, len(mine), *out))


if __name__ == "__main__":
    main()
