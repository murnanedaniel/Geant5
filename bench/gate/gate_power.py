#!/usr/bin/env python3
"""What a paired test can resolve, from replicas: the same generator events simulated several times with other seeds.

    gate_power.py <summaries of replicated runs>... --events 102400 [--result out.json]

For every quantity of bench/gate/event_summary.py, with n replicas per generator event:
  within    the spread over the replicas of one generator event, pooled over the events
  between   the spread of the generator events themselves: var(event means) - within^2 / n, because the mean of
            n replicas still carries a share within^2 / n of the simulation spread
and the standard error of a relative difference at --events events
  paired, other seeds   sqrt(2 within^2 / N). Reference and test simulate the same generator event with
                        independent random numbers and the same spread.
  unpaired              sqrt(2 (between^2 + within^2) / N)
With common seeds the paired variance is 2 within^2 (1 - c), with c the correlation between the two simulations
of an event. The paired figure above is an upper limit only if c is not negative, which is assumed and not
measured here.
The last field is the probability that a paired test with other seeds passes at 0.1% when there is no true
shift: 2 Phi(0.001 / s - 2) - 1. The target of the page is 0.9.
"""
import argparse
from statistics import NormalDist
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
    key = ["run", "gen_file", "gen_event"]
    reps = d.groupby(key).size()
    if reps.nunique() != 1 or reps.iloc[0] < 2:
        raise SystemExit("every generator event needs the same number of replicas, at least 2 (found %d to %d)" % (reps.min(), reps.max()))
    n = int(reps.iloc[0])
    rows = []
    print("%d rows, %d generator events, %d to %d replicas each" % (len(d), len(reps), reps.min(), reps.max()))
    print("%-28s %12s %10s %10s %12s %12s" % ("quantity", "mean", "between %", "within %", "paired se %", "unpaired se %"))
    for c in d.columns:
        if c in ("run", "event_id", "gen_event", "gen_file") or c.startswith("res_"):
            continue
        g = d.groupby(key)[c]
        m = d[c].mean()
        within = float(np.sqrt(g.var().mean()))
        between = float(np.sqrt(max(g.mean().var() - within ** 2 / n, 0.0)))
        row = {"quantity": c, "mean": float(m), "between": between / m, "within": within / m,
               "paired_std_err": float(np.sqrt(2) * within / m / np.sqrt(a.events)),
               "unpaired_std_err": float(np.sqrt(2 * (between ** 2 + within ** 2)) / m / np.sqrt(a.events))}
        # probability that d +- 2 s lies inside +-0.1% when there is no true shift
        row["pass_probability_at_zero_shift"] = (1.0 if row["paired_std_err"] == 0 else
                                                 max(0.0, 2 * NormalDist().cdf(0.001 / row["paired_std_err"] - 2) - 1))
        rows.append(row)
        print("%-28s %12.6g %10.2f %10.2f %12.4f %12.4f" % (c, m, 100 * row["between"], 100 * row["within"],
              100 * row["paired_std_err"], 100 * row["unpaired_std_err"]))
    if a.result:
        with open(a.result, "w") as f:
            json.dump({"events": a.events, "generator_events": int(len(reps)), "replicas": int(reps.max()),
                       "quantities": rows}, f, indent=1)


if __name__ == "__main__":
    main()
