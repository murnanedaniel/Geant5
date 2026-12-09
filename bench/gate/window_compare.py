#!/usr/bin/env python3
"""Tracker simhits inside a time window, test against reference, event by event (docs/benchmarks/neutrons.md).

    window_compare.py --ref <chain runs dir> --ref-summaries <dir> --test <chain runs dir> --test-summaries <dir> \\
                      --runs 1000 1002 ... [--windows 25 50 100] [--json out.json]

The chain directories hold <run - 1000>/tracker_simhits/*.parquet. Events are paired on the generator event, as in
the gate: the summaries of bench/gate/event_summary.py (a directory of run_<run>.parquet, or one file with a run column)
give gen_event for every event_id. The
tool stops unless every reference event of the runs has a partner in the test. For each window W (ns, global time) it gives
the mean number of simhits with true_time <= W per event in both samples, the relative shift and its standard
error from the paired differences. true_time is stored in mm/c.
"""
import argparse, glob, json, os, sys
import numpy as np
import pyarrow.parquet as pq

C = 299.792458  # mm per ns


def load(d, summaries, run, windows):
    t = pq.read_table(glob.glob("%s/%d/tracker_simhits/*.parquet" % (d, run - 1000))[0], columns=["event_id", "true_time"]).to_pydict()
    if os.path.isdir(summaries):
        k = pq.read_table("%s/run_%d.parquet" % (summaries, run), columns=["event_id", "gen_event"]).to_pydict()
    else:
        k = pq.read_table(summaries, columns=["run", "event_id", "gen_event"], filters=[("run", "=", run)]).to_pydict()
    key = dict(zip(k["event_id"], k["gen_event"]))
    out = {}
    for e, tt in zip(t["event_id"], t["true_time"]):
        tt = np.asarray(tt) / C
        out[key[e]] = [int((tt <= w).sum()) for w in windows] + [tt.size]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", required=True); ap.add_argument("--test", required=True)
    ap.add_argument("--ref-summaries", required=True); ap.add_argument("--test-summaries", required=True)
    ap.add_argument("--runs", nargs="+", type=int, required=True)
    ap.add_argument("--windows", nargs="+", type=float, default=[25, 50, 100])
    ap.add_argument("--json")
    a = ap.parse_args()
    r_all, t_all, seen, paired = [], [], 0, 0
    for run in a.runs:
        r = load(a.ref, a.ref_summaries, run, a.windows); t = load(a.test, a.test_summaries, run, a.windows)
        for g in r:
            seen += 1
            if g in t:
                paired += 1; r_all.append(r[g]); t_all.append(t[g])
    if paired != seen:
        sys.exit("only %d of %d reference events pair" % (paired, seen))
    r_all = np.asarray(r_all, dtype=np.float64); t_all = np.asarray(t_all, dtype=np.float64)
    rows = []
    print("paired events %d of %d" % (paired, seen))
    print("%-22s %12s %12s %9s %9s" % ("simhits with time", "reference", "test", "diff %", "s.e. %"))
    for i, w in enumerate(list(a.windows) + [None]):
        R, T = r_all[:, i].mean(), t_all[:, i].mean()
        se = (t_all[:, i] - (T / R) * r_all[:, i]).std(ddof=1) / np.sqrt(paired) / R
        name = "all times" if w is None else "<= %g ns" % w
        print("%-22s %12.2f %12.2f %+9.3f %9.3f" % (name, R, T, 100 * (T / R - 1), 100 * se))
        rows.append({"window_ns": w, "reference": R, "test": T, "shift": T / R - 1, "stderr": se})
    if a.json:
        json.dump({"ref": a.ref, "test": a.test, "runs": a.runs, "paired": paired, "seen": seen, "rows": rows}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
