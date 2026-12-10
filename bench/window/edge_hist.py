#!/usr/bin/env python3
"""Tracker simhits per retarded-time bin, test against reference, paired by event (docs/benchmarks/readout_window.md).

    edge_hist.py --ref <chain runs dir> --test <chain runs dir> --runs 1000 1002 ... [--json out.json]

Both samples have the same window. A limit that removes more than the tracks past it shows as a deficit that grows
towards the edge, which the sums of the physics gate dilute. The time is the stored hit time (true_time, mm/c) less
|x|/c of the stored hit position. The events of a run are paired by event_id: both chains number them in file order.
"""
import argparse, glob, json
import numpy as np
import pyarrow.parquet as pq

BINS = [0, 5, 10, 15, 20, 22, 23, 24, 24.5, 25.01]


def table(d, run):
    n = None
    for f in glob.glob("%s/%d/tracker_simhits/*.parquet" % (d, run - 1000)):
        t = pq.read_table(f, columns=["event_id", "true_time", "true_x", "true_y", "true_z"])
        col = {c: t[c].combine_chunks() for c in t.column_names}
        ev = np.repeat(col["event_id"].to_numpy(), np.diff(col["true_time"].offsets.to_numpy()))
        v = {c: col[c].flatten().to_numpy().astype(float) for c in t.column_names if c != "event_id"}
        tau = (v["true_time"] - np.sqrt(v["true_x"]**2 + v["true_y"]**2 + v["true_z"]**2)) / 299.792458
        ids = np.sort(col["event_id"].to_numpy())
        h = np.histogram2d(np.searchsorted(ids, ev), np.maximum(tau, 0), bins=[np.arange(len(ids) + 1), BINS])[0]
        late = np.bincount(np.searchsorted(ids, ev)[tau >= BINS[-1]], minlength=len(ids))
        part = (ids, np.column_stack([h, late]))
        if n is not None:
            raise SystemExit("run %d of %s has more than one file" % (run, d))
        n = part
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--runs", type=int, nargs="+", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    R, T = [], []
    for r in a.runs:
        (ir, hr), (it, ht) = table(a.ref, r), table(a.test, r)
        if not np.array_equal(ir, it):
            raise SystemExit("run %d: the two samples hold different events" % r)
        R.append(hr), T.append(ht)
    R, T = np.concatenate(R), np.concatenate(T)
    rows = []
    print("%d paired events\n%-14s %10s %10s %9s %8s" % (len(R), "t - r/c (ns)", "reference", "test", "diff %", "s.e. %"))
    for i in range(R.shape[1]):
        name = "%g to %g" % (BINS[i], BINS[i + 1]) if i + 1 < len(BINS) else "past the edge"
        mr, mt = R[:, i].mean(), T[:, i].mean()
        d, se = ((mt / mr - 1, (T[:, i] - mt / mr * R[:, i]).std(ddof=1) / len(R)**.5 / mr) if mr else (float("nan"),) * 2)
        rows.append({"bin": name, "reference": mr, "test": mt, "shift": d, "stderr": se})
        print("%-14s %10.3f %10.3f %+9.3f %8.3f" % (name, mr, mt, 100 * d, 100 * se))
    if a.json:
        json.dump({"events": len(R), "ref": a.ref, "test": a.test, "runs": a.runs, "rows": rows}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
