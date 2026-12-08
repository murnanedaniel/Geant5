#!/usr/bin/env python3
"""Paired CPU time of two builds that ran the same events side by side.

  python3 bench/paired_timing.py <reference plugin dir> <candidate plugin dir> [--json out.json]

Each directory holds the plugin files (bench.json) of one pool of one-thread workers, named
by worker (w000.json, ...), from bench/jobs/exact_role.sh. Workers of the same name ran the
same events with the same seed. Two figures:

- loop: CPU time of each worker's event loop (everything between its first and last event),
  paired by worker.
- event: CPU time of each event cycle (end of the previous event to the end of this one, so
  the end-of-event work of the previous event is inside), paired by event, first event of
  each worker left out.

The ratio is candidate over reference, as the ratio of sums and as the mean of the per-pair
log ratios with its standard error.
"""
import argparse
import glob
import json
import math
import os
import sys


def load(d):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "*.json"))):
        with open(p) as f:
            out[os.path.basename(p)[:-5]] = json.load(f)
    return out


def stats(pairs):
    a = sum(x for x, _ in pairs)
    b = sum(y for _, y in pairs)
    logs = [math.log(y / x) for x, y in pairs if x > 0 and y > 0]
    n = len(logs)
    m = sum(logs) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in logs) / (n - 1)) if n > 1 else float("nan")
    return {"pairs": n, "reference_s": round(a, 3), "candidate_s": round(b, 3), "ratio_of_sums": round(b / a, 5),
            "mean_log_ratio": round(m, 5), "stderr_log_ratio": round(sd / math.sqrt(n), 5)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    ref, cand = load(a.reference), load(a.candidate)
    common = sorted(set(ref) & set(cand))
    loop = [(ref[w]["event_loop_process_cpu_s"], cand[w]["event_loop_process_cpu_s"]) for w in common]
    ev = []
    for w in common:
        er = {e["event"]: e for e in ref[w]["events"]}
        ec = {e["event"]: e for e in cand[w]["events"]}
        first = min(er)
        for k in sorted(set(er) & set(ec)):
            if k != first:
                ev.append((er[k]["cycle_cpu_s"], ec[k]["cycle_cpu_s"]))
    rep = {"reference": a.reference, "candidate": a.candidate, "workers": len(common),
           "loop": stats(loop), "event": stats(ev)}
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
