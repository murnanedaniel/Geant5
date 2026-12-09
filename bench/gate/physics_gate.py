#!/usr/bin/env python3
"""The physics gate: a test sample against the reference, quantity by quantity (docs/benchmarks/physics_gate.md).

    physics_gate.py --ref REF... --test TEST... [--unpaired] [--ignore-run] [--threshold 0.001] [--result out.json]

REF and TEST are per-event summaries of bench/gate/event_summary.py (files or directories of *.parquet).

Paired (default): events are matched on (run, gen_key), or on gen_key alone with --ignore-run, so the test
sample must be made from the same generator events as the reference. For a quantity with per-event values r
(reference) and t (test) the tool prints

    relative difference   mean(t - r) / mean(r)
    standard error        sd(t - r) / sqrt(N) / mean(r)

A ratio of two sums, such as the mean absolute residual per matched track, is linearised first: with
R = sum(a) / sum(b), each event contributes (a - R b) / mean(b), and the difference of the two ratios is
treated like a mean. Unpaired (--unpaired): the two samples are independent and the standard error is
sqrt(var(t) / N_t + var(r) / N_r) / mean(r). Generator samples (--weighted) are unpaired and every quantity
is a weighted mean, the ratio sum(w x) / sum(w).

Verdict at threshold T (0.1% by default), with d the relative difference and s its standard error:
    pass         |d| < T and 2 s <= T   the sample would have shown a shift of T at two standard errors
    fail         |d| >= T and |d| > 3 s   three standard errors, because some sixty quantities are tested at once
    unresolved   everything else: the sample cannot tell
The exit code is 0 if every quantity passes, 1 if any fails, 2 if none fails and some are unresolved.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
import pandas as pd

KEYS = ("run", "event_id", "gen_key")
RATIOS = [  # name, numerator, denominator
    ("hits_per_track", "tracks_hits", "tracks"),
    ("matched_fraction", "tracks_matched", "tracks"),
    ("res_abs_d0", "res_abs_d0", "tracks_matched_prompt"),
    ("res_abs_z0", "res_abs_z0", "tracks_matched_prompt"),
    ("res_abs_phi", "res_abs_phi", "tracks_matched"),
    ("res_abs_theta", "res_abs_theta", "tracks_matched"),
    ("res_abs_qop_rel", "res_abs_qop_rel", "tracks_matched"),
    ("energy_per_pfo", "pfo_energy", "pfos"),
]
# A bias is near zero, so its change is given in units of the mean absolute residual of the reference.
BIASES = [("bias_" + k, "res_sum_" + k, den, "res_abs_" + k) for k, den in (
    ("d0", "tracks_matched_prompt"), ("z0", "tracks_matched_prompt"), ("phi", "tracks_matched"),
    ("theta", "tracks_matched"), ("qop_rel", "tracks_matched"))]


def load(paths):
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, "*.parquet"))) if os.path.isdir(p) else [p]
    if not files:
        raise SystemExit("no summary files in %s" % paths)
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def linear(df, num, den, ratio):
    return (df[num].to_numpy(float) - ratio * df[den].to_numpy(float)) / df[den].mean()


def stat(r, t, scale, paired):
    """Difference of the means of t and r, and its standard error, both divided by scale."""
    if paired:
        d = t - r
        return d.mean() / scale, d.std(ddof=1) / np.sqrt(len(d)) / scale
    return (t.mean() - r.mean()) / scale, np.sqrt(t.var(ddof=1) / len(t) + r.var(ddof=1) / len(r)) / scale


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", nargs="+", required=True)
    ap.add_argument("--test", nargs="+", required=True)
    ap.add_argument("--unpaired", action="store_true")
    ap.add_argument("--ignore-run", action="store_true", help="match on gen_key alone")
    ap.add_argument("--weighted", action="store_true",
                    help="generator summaries (gen_event_summary.py): unpaired weighted means sum(w x) / sum(w)")
    ap.add_argument("--threshold", type=float, default=0.001)
    ap.add_argument("--only", nargs="*", default=None, help="quantities to report (default: all)")
    ap.add_argument("--result", default=None)
    a = ap.parse_args()
    ref, test = load(a.ref), load(a.test)
    paired = not (a.unpaired or a.weighted)
    ratios, biases = RATIOS, BIASES
    if a.weighted:
        ratios, biases = [(c[2:], c, "w") for c in ref.columns if c.startswith("w_")], []
    info = {"reference_events": len(ref), "test_events": len(test), "paired": paired, "threshold": a.threshold}
    if paired:
        on = ["gen_key"] if a.ignore_run else ["run", "gen_key"]
        for name, df in (("reference", ref), ("test", test)):
            if df.duplicated(on).any():
                raise SystemExit("%s: %d events share a key %s" % (name, df.duplicated(on).sum(), on))
        m = ref.merge(test, on=on, suffixes=("_r", "_t"))
        info["matched_events"] = len(m)
        if len(m) == 0:
            raise SystemExit("no event of the test sample is in the reference")
        ref = m[[c for c in m.columns if c.endswith("_r")]].rename(columns=lambda c: c[:-2])
        test = m[[c for c in m.columns if c.endswith("_t")]].rename(columns=lambda c: c[:-2])
    cols = [c for c in ref.columns if c in test.columns and c not in KEYS and not c.startswith("res_")]
    if a.weighted:
        cols = []
    rows = []
    for c in cols:
        r, t = ref[c].fillna(0).to_numpy(float), test[c].fillna(0).to_numpy(float)
        if r.mean() == 0:
            continue
        d, s = stat(r, t, r.mean(), paired)
        rows.append({"quantity": c, "kind": "mean", "reference": r.mean(), "test": t.mean(), "rel_diff": d, "std_err": s})
    for name, num, den in ratios:
        if num not in ref.columns or den not in ref.columns or num not in test.columns:
            continue
        rr, rt = ref[num].sum() / ref[den].sum(), test[num].sum() / test[den].sum()
        d, s = stat(linear(ref, num, den, rr), linear(test, num, den, rt), rr, paired)
        rows.append({"quantity": name, "kind": "ratio", "reference": rr, "test": rt, "rel_diff": (rt - rr) / rr, "std_err": s})
    for name, num, den, width in biases:
        if num not in ref.columns or width not in ref.columns or num not in test.columns:
            continue
        rr, rt = ref[num].sum() / ref[den].sum(), test[num].sum() / test[den].sum()
        w = ref[width].sum() / ref[den].sum()
        d, s = stat(linear(ref, num, den, rr), linear(test, num, den, rt), w, paired)
        rows.append({"quantity": name, "kind": "bias / mean abs residual", "reference": rr, "test": rt,
                     "rel_diff": (rt - rr) / w, "std_err": s})
    if a.only:
        rows = [x for x in rows if x["quantity"] in a.only]
    T = a.threshold
    for x in rows:
        d, s = abs(x["rel_diff"]), x["std_err"]
        x["resolves"] = 2 * s
        x["verdict"] = "pass" if d < T and 2 * s <= T else "fail" if d >= T and d > 3 * s else "unresolved"
    n = {v: sum(x["verdict"] == v for x in rows) for v in ("pass", "fail", "unresolved")}
    info.update(n)
    print("reference %d events, test %d events, %s" % (info["reference_events"], info["test_events"],
          "paired on %d events" % info["matched_events"] if paired else "unpaired"))
    print("%-28s %14s %14s %11s %11s %11s  %s" % ("quantity", "reference", "test", "diff %", "std err %", "resolves %", "verdict"))
    for x in rows:
        print("%-28s %14.6g %14.6g %+11.4f %11.4f %11.4f  %s" % (x["quantity"], x["reference"], x["test"],
              100 * x["rel_diff"], 100 * x["std_err"], 100 * x["resolves"], x["verdict"]))
    print("threshold %.3g%%: %d pass, %d fail, %d unresolved" % (100 * T, n["pass"], n["fail"], n["unresolved"]))
    if a.result:
        with open(a.result, "w") as f:
            json.dump({"info": info, "quantities": rows}, f, indent=1)
    return 1 if n["fail"] else 2 if n["unresolved"] else 0


if __name__ == "__main__":
    sys.exit(main())
