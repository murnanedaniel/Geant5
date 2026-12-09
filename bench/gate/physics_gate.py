#!/usr/bin/env python3
"""The physics gate: a test sample against the reference, quantity by quantity (docs/benchmarks/physics_gate.md).

    physics_gate.py --ref REF... --test TEST... --subset 1000:0-1279,1002:0-1279 [--result out.json]
    physics_gate.py --ref REF... --test TEST... --weighted --mode generation \\
                    --expect-ref-events N --expect-test-events M

REF and TEST are per-event summaries (files or directories of *.parquet) of bench/gate/event_summary.py, or of
bench/gate/gen_event_summary.py with --weighted.

Coverage. Nothing is dropped silently.
  paired (default)  events are named by (run, gen_event). --subset (or --subset-file, lines "run first last")
                    declares the generator events of the test. The test must hold exactly those events, each
                    once, and the reference must hold every one of them.
  unpaired          --unpaired, or --weighted for generator samples. --expect-ref-events and
                    --expect-test-events declare the two sample sizes.
Every quantity of the reference (or of --only) must exist in the test and give a finite result. A missing
column, a missing value, a reference mean that is not clearly away from zero, an unstable sum of signed weights
or an empty selection is an error (exit code 3).

Estimate. For a quantity with value R in the reference and T in the test the tool gives the relative shift
d = T / R - 1 and its standard error s. Each event enters through its influence on the estimate: x - mean for
a mean, (a - Q b) / mean(b) for a ratio Q = sum(a) / sum(b). With f_t and f_r the influences in the two samples,

    paired     s = sd(f_t / R - (T / R) f_r / R) / sqrt(N)       over the N common events
    unpaired   s^2 = var(f_t) / (N_t R^2) + (T / R)^2 var(f_r) / (N_r R^2)

so the uncertainty of the reference is included. A bias (a mean residual) is near zero: its shift is given in
units of the mean absolute residual of the reference, whose own uncertainty is included in the same way.

Verdict, --mode equivalence (default), threshold L (0.1%):
    pass         the interval d +- 2 s lies inside (-L, +L)
    fail         the interval d +- 2 s lies wholly beyond +L or wholly beyond -L
    unresolved   everything else
"All quantities pass" needs no correction for the number of quantities: each one has to pass on its own. A
fail is one test out of K, so the tool also says whether it stands with the interval widened to the
family-wise level --alpha (0.05) over the K quantities (Bonferroni).
A quantity can pass only if 2 s < L: the column "2 se" is what the sample resolves.

Verdict, --mode generation (decision 0007): a quantity is "within" if |d| <= 2 s and "beyond" otherwise. The
change is accepted if no quantity is beyond. The sample sizes and standard errors are printed with the result.

Exit code: 0 all pass (or accepted), 1 a fail (or a quantity beyond), 2 unresolved and no fail, 3 invalid input.
"""
import argparse
import glob
import json
import math
import os
import statistics
import sys

import numpy as np
import pandas as pd

KEYS = ("run", "event_id", "gen_event", "event")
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
BIASES = [("bias_" + k, "res_sum_" + k, den, "res_abs_" + k) for k, den in (
    ("d0", "tracks_matched_prompt"), ("z0", "tracks_matched_prompt"), ("phi", "tracks_matched"),
    ("theta", "tracks_matched"), ("qop_rel", "tracks_matched"))]
MIN_SIGNIFICANCE = 5.0   # a mean used as a scale or a denominator must be this many standard errors from zero


class Invalid(Exception):
    pass


def die(msg):
    print("invalid: " + msg, file=sys.stderr)
    sys.exit(3)


def load(paths):
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, "*.parquet"))) if os.path.isdir(p) else [p]
    if not files:
        die("no summary files in %s" % paths)
    return pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)


def parse_subset(a):
    items = []
    if a.subset_file:
        for line in open(a.subset_file):
            if line.strip():
                r, lo, hi = line.split()
                items.append((int(r), int(lo), int(hi)))
    for part in (a.subset or "").split(","):
        if part:
            r, span = part.split(":")
            lo, hi = span.split("-")
            items.append((int(r), int(lo), int(hi)))
    if not items:
        die("a paired test needs --subset or --subset-file: the generator events the test is made of")
    keys = set()
    for r, lo, hi in items:
        for e in range(lo, hi + 1):
            if (r, e) in keys:
                die("subset names event %d of run %d twice" % (e, r))
            keys.add((r, e))
    return keys


def column(df, name):
    if name not in df.columns:
        raise Invalid("column %s is missing" % name)
    v = df[name].to_numpy(float)
    if not np.isfinite(v).all():
        raise Invalid("column %s has %d missing or non-finite values" % (name, int((~np.isfinite(v)).sum())))
    return v


def stable(v, what):
    """The mean of v, which must be clearly away from zero."""
    m = v.mean()
    se = v.std(ddof=1) / math.sqrt(len(v))
    if not np.isfinite(m) or m == 0 or abs(m) < MIN_SIGNIFICANCE * se:
        raise Invalid("%s: mean %.4g with standard error %.2g is not clearly away from zero" % (what, m, se))
    return m


def mean_inf(df, c):
    v = column(df, c)
    return v.mean(), v - v.mean()


def ratio_inf(df, num, den):
    a, b = column(df, num), column(df, den)
    mb = stable(b, "denominator " + den)
    q = a.mean() / mb
    return q, (a - q * b) / mb


def shift(theta_r, f_r, theta_t, f_t, scale, f_scale, paired):
    """d = (theta_t - theta_r) / scale and its standard error. scale is a reference quantity with influence
    f_scale; for a relative shift scale is theta_r itself."""
    d = (theta_t - theta_r) / scale
    # d(d) = f_t / scale - f_r / scale - d f_scale / scale
    ref_part = (f_r + d * f_scale) / scale
    test_part = f_t / scale
    if paired:
        e = test_part - ref_part
        s = e.std(ddof=1) / math.sqrt(len(e))
    else:
        s = math.sqrt(test_part.var(ddof=1) / len(test_part) + ref_part.var(ddof=1) / len(ref_part))
    if not (np.isfinite(d) and np.isfinite(s) and s >= 0):
        raise Invalid("shift %r with standard error %r is not finite" % (d, s))
    return float(d), float(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", nargs="+", required=True)
    ap.add_argument("--test", nargs="+", required=True)
    ap.add_argument("--subset", default=None, help="paired: run:first-last[,run:first-last...] generator events of the test")
    ap.add_argument("--subset-file", default=None, help="paired: lines 'run first last'")
    ap.add_argument("--average-test-replicas", action="store_true",
                    help="paired: the test holds every event the same number of times (other seeds); use their mean")
    ap.add_argument("--unpaired", action="store_true")
    ap.add_argument("--weighted", action="store_true",
                    help="generator summaries (gen_event_summary.py): unpaired weighted means sum(w x) / sum(w)")
    ap.add_argument("--expect-ref-events", type=int, default=None)
    ap.add_argument("--expect-test-events", type=int, default=None)
    ap.add_argument("--mode", choices=["equivalence", "generation"], default="equivalence")
    ap.add_argument("--threshold", type=float, default=0.001)
    ap.add_argument("--alpha", type=float, default=0.05, help="family-wise level for the statement that a fail stands")
    ap.add_argument("--only", nargs="*", default=None, help="quantities to test (default: all)")
    ap.add_argument("--extra", action="append", default=[], metavar="NAME:DIFF:SE",
                    help="a quantity measured elsewhere (relative difference and its standard error), "
                         "for example the per-run cross-section; it takes part in the verdict")
    ap.add_argument("--result", default=None)
    a = ap.parse_args()
    ref, test = load(a.ref), load(a.test)
    paired = not (a.unpaired or a.weighted)
    info = {"mode": a.mode, "paired": paired, "threshold": a.threshold, "reference_events": len(ref),
            "test_events": len(test)}

    if paired:
        for name, df in (("reference", ref), ("test", test)):
            if "gen_event" not in df.columns:
                die("%s has no gen_event column: make the summaries with event_summary.py --hepmc" % name)
        want = parse_subset(a)
        on = ["run", "gen_event"]
        if a.average_test_replicas:
            n = test.groupby(on).size()
            if n.nunique() != 1:
                die("test: events have %d to %d replicas, not the same number" % (n.min(), n.max()))
            info["test_replicas"] = int(n.iloc[0])
            test = test.drop(columns=[c for c in ("event_id",) if c in test.columns]).groupby(on, as_index=False).mean()
        for name, df in (("reference", ref), ("test", test)):
            if df.duplicated(on).any():
                die("%s: %d rows repeat an event" % (name, int(df.duplicated(on).sum())))
        have = set(zip(test.run.astype(int), test.gen_event.astype(int)))
        if have != want:
            die("test does not hold the declared subset: %d declared events missing, %d events not declared"
                % (len(want - have), len(have - want)))
        inref = set(zip(ref.run.astype(int), ref.gen_event.astype(int)))
        if want - inref:
            die("%d declared events are not in the reference" % len(want - inref))
        info["reference_events"] = len(ref)
        ref = test[on].merge(ref, on=on, how="left", validate="one_to_one").reset_index(drop=True)
        test = test.reset_index(drop=True)
        if not ((ref.run.to_numpy() == test.run.to_numpy()).all()
                and (ref.gen_event.to_numpy() == test.gen_event.to_numpy()).all()):
            die("internal: reference and test rows are not aligned")
        info["matched_events"] = len(test)
        info["subset_events"] = len(want)
    else:
        if a.expect_ref_events is None or a.expect_test_events is None:
            die("an unpaired test needs --expect-ref-events and --expect-test-events")
        if len(ref) != a.expect_ref_events or len(test) != a.expect_test_events:
            die("reference has %d events (declared %d), test has %d (declared %d)"
                % (len(ref), a.expect_ref_events, len(test), a.expect_test_events))

    # the quantities, from the reference
    plan = []
    if a.weighted:
        if "w" not in ref.columns:
            die("--weighted needs generator summaries with a column w")
        plan += [(c[2:], "ratio", (c, "w")) for c in ref.columns if c.startswith("w_")]
    else:
        plan += [(c, "mean", (c,)) for c in ref.columns if c not in KEYS and not c.startswith("res_")]
        plan += [(n, "ratio", (num, den)) for n, num, den in RATIOS if num in ref.columns and den in ref.columns]
        plan += [(n, "bias", (num, den, w)) for n, num, den, w in BIASES if num in ref.columns and w in ref.columns]
    if a.only is not None:
        known = {p[0] for p in plan}
        unknown = [q for q in a.only if q not in known]
        if unknown or not a.only:
            die("--only selects nothing or names quantities that do not exist: %s" % unknown)
        plan = [p for p in plan if p[0] in a.only]
    if not plan and not a.extra:
        die("no quantity selected")

    rows, bad = [], []
    for name, kind, cols in plan:
        try:
            if kind == "mean":
                tr, fr = mean_inf(ref, cols[0])
                tt, ft = mean_inf(test, cols[0])
                stable(column(ref, cols[0]), "reference " + name)
                d, s = shift(tr, fr, tt, ft, tr, fr, paired)
            elif kind == "ratio":
                tr, fr = ratio_inf(ref, *cols)
                tt, ft = ratio_inf(test, *cols)
                if tr == 0:
                    raise Invalid("reference ratio is zero")
                d, s = shift(tr, fr, tt, ft, tr, fr, paired)
            else:
                tr, fr = ratio_inf(ref, cols[0], cols[1])
                tt, ft = ratio_inf(test, cols[0], cols[1])
                w, fw = ratio_inf(ref, cols[2], cols[1])
                if w <= 0:
                    raise Invalid("reference width is not positive")
                d, s = shift(tr, fr, tt, ft, w, fw, paired)
                kind = "bias / mean abs residual"
            rows.append({"quantity": name, "kind": kind, "reference": float(tr), "test": float(tt), "rel_diff": d, "std_err": s})
        except Invalid as e:
            bad.append("%s: %s" % (name, e))
    for x in a.extra:
        try:
            n, d, s = x.split(":")
            d, s = float(d), float(s)
            if not (np.isfinite(d) and np.isfinite(s) and s >= 0):
                raise ValueError
        except ValueError:
            die("--extra %r is not NAME:DIFF:SE with a finite difference and a non-negative standard error" % x)
        rows.append({"quantity": n, "kind": "given", "reference": None, "test": None, "rel_diff": d, "std_err": s})
    if bad:
        for b in bad:
            print("invalid: " + b, file=sys.stderr)
        die("%d of %d quantities gave no valid result" % (len(bad), len(plan)))

    L, K = a.threshold, len(rows)
    zf = statistics.NormalDist().inv_cdf(1 - a.alpha / (2 * K))
    info.update({"quantities": K, "alpha": a.alpha, "familywise_z": zf})
    for x in rows:
        d, s = x["rel_diff"], x["std_err"]
        x["two_se"] = 2 * s
        if a.mode == "generation":
            x["verdict"] = "within" if abs(d) <= 2 * s else "beyond"
        else:
            x["verdict"] = "pass" if abs(d) + 2 * s < L else "fail" if abs(d) - 2 * s > L else "unresolved"
            x["fail_stands_familywise"] = bool(abs(d) - zf * s > L)
    names = ("within", "beyond") if a.mode == "generation" else ("pass", "fail", "unresolved")
    n = {v: sum(x["verdict"] == v for x in rows) for v in names}
    info.update(n)
    head = "reference %d events, test %d events, " % (info["reference_events"], info["test_events"])
    print(head + ("paired on %d events" % info["matched_events"] if paired else "unpaired"))
    print("%-28s %14s %14s %11s %11s %11s  %s" % ("quantity", "reference", "test", "diff %", "std err %", "2 se %", "verdict"))
    for x in rows:
        r = "%14s %14s" % ("", "") if x["reference"] is None else "%14.6g %14.6g" % (x["reference"], x["test"])
        print("%-28s %s %+11.4f %11.4f %11.4f  %s" % (x["quantity"], r, 100 * x["rel_diff"], 100 * x["std_err"],
              100 * x["two_se"], x["verdict"]))
    if a.mode == "generation":
        info["accepted"] = n["beyond"] == 0
        print("generation rule (two standard errors): %d within, %d beyond: %s"
              % (n["within"], n["beyond"], "accepted" if info["accepted"] else "not accepted"))
        code = 0 if info["accepted"] else 1
    else:
        stands = sum(x["verdict"] == "fail" and x["fail_stands_familywise"] for x in rows)
        info["fail_stands_familywise"] = stands
        can = sum(x["two_se"] < L for x in rows)
        info["resolvable"] = can
        print("threshold %.3g%%: %d pass, %d fail (%d stand at family-wise %.2g over %d quantities), %d unresolved; "
              "%d of %d have 2 se below the threshold" % (100 * L, n["pass"], n["fail"], stands, a.alpha, K, n["unresolved"], can, K))
        code = 1 if n["fail"] else 2 if n["unresolved"] else 0
    if a.result:
        with open(a.result, "w") as f:
            json.dump({"info": info, "quantities": rows}, f, indent=1)
    return code


if __name__ == "__main__":
    sys.exit(main())
