#!/usr/bin/env python3
"""What a paired test can resolve, from replicas: the same generator events simulated several times with other seeds.

    gate_power.py <summaries of replicated runs>... --events 102400 [--result out.json]

For every quantity of bench/gate/event_summary.py: the spread between generator events, the spread within one
generator event over the replicas, and the standard error of a relative difference at --events events,
paired on the generator event (sqrt(2) x within / sqrt(N)) and unpaired (sqrt(2 (between^2 + within^2) / N)).
The paired figure is for a test sample with its own random numbers. With common seeds it is an upper limit.
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--events", type=int, default=102400)
    ap.add_argument("--result", default=None)
    a = ap.parse_args()
    files = []
    for p in a.paths:
        files += sorted(glob.glob(os.path.join(p, "*.parquet"))) if os.path.isdir(p) else [p]
    d = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    reps = d.groupby("gen_key").size()
    rows = []
    print("%d rows, %d generator events, %d to %d replicas each" % (len(d), len(reps), reps.min(), reps.max()))
    print("%-28s %12s %10s %10s %12s %12s" % ("quantity", "mean", "between %", "within %", "paired se %", "unpaired se %"))
    for c in d.columns:
        if c in ("run", "event_id", "gen_key") or c.startswith("res_"):
            continue
        g = d.groupby("gen_key")[c]
        m = d[c].mean()
        within = float(np.sqrt(g.var().mean()))
        between = float(g.mean().std())
        row = {"quantity": c, "mean": float(m), "between": between / m, "within": within / m,
               "paired_std_err": float(np.sqrt(2) * within / m / np.sqrt(a.events)),
               "unpaired_std_err": float(np.sqrt(2 * (between ** 2 + within ** 2)) / m / np.sqrt(a.events))}
        rows.append(row)
        print("%-28s %12.6g %10.2f %10.2f %12.4f %12.4f" % (c, m, 100 * row["between"], 100 * row["within"],
              100 * row["paired_std_err"], 100 * row["unpaired_std_err"]))
    if a.result:
        with open(a.result, "w") as f:
            json.dump({"events": a.events, "generator_events": int(len(reps)), "replicas": int(reps.max()),
                       "quantities": rows}, f, indent=1)


if __name__ == "__main__":
    main()
