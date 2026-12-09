#!/usr/bin/env python3
"""The physics gate: a test sample against the reference, quantity by quantity (docs/benchmarks/physics_gate.md).

    physics_gate.py --ref REF... --test TEST... --subset 1000:0-1279,1002:0-1279 [--result out.json]
    physics_gate.py --ref REF... --test TEST... --weighted --mode generation \\
                    --expect-ref-events N --expect-test-events M

REF and TEST are per-event summaries (files or directories of *.parquet) of bench/gate/event_summary.py, or of
bench/gate/gen_event_summary.py with --weighted.

Coverage. Nothing is dropped silently.
  paired (default)  events are named by (run, gen_file, gen_event). --subset (or --subset-file, lines
                    "run first last") declares the generator events of the test. The test must hold exactly
                    those events, each once, and the reference must hold every one of them, read from the
                    same generator file.
  unpaired          --unpaired, or --weighted for generator samples. --expect-ref-events, --expect-test-events,
                    --expect-ref-runs and --expect-test-runs declare the two samples. A repeated event, or a
                    run that holds the same events and values as another run of either sample, is an error.
A file may be given once on one side, and the same path on both sides is an error, so the reference cannot be
its own test. A paired test at another path whose values all equal the reference is the bit-identity case. Equal
summaries are written as equal bytes, so the content cannot tell such a test from a copy of the reference: the
caller states its origin with --test-produced-by, which is recorded in the result with the file hashes. Without
the flag the test is refused. Equal summaries do not
prove equal files: bench/gate/bitwise.py compares the outputs themselves.
The list of quantities is fixed in this file (DOWNSTREAM, RATIOS, BIASES, GENERATION, PER_RUN) and does not
depend on what the reference holds: a quantity that is missing from the reference or the test is an error.
--only selects fewer and is refused for a generation verdict. A missing or non-finite value anywhere, a divisor
(reference value, weight sum, track count or residual width) within five standard errors of zero, a reversed
subset range or an empty selection is an error (exit code 3).

Estimate. For a quantity with value R in the reference and T in the test the tool gives the relative shift
d = T / R - 1 and its standard error s. Each event enters through its influence on the estimate: x - mean for
a mean, (a - Q b) / mean(b) for a ratio Q = sum(a) / sum(b). With f_t and f_r the influences in the two samples,

    paired     s = sd(f_t / R - (T / R) f_r / R) / sqrt(N)       over the N common events
    unpaired   s^2 = var(f_t) / (N_t R^2) + (T / R)^2 var(f_r) / (N_r R^2)

so the uncertainty of the reference is included. A bias (a mean residual) is near zero: its shift is given in
units of the mean absolute residual of the reference, whose own uncertainty is included in the same way.

Verdict, --mode equivalence (default), threshold L (0.1%):
    identical    every paired value of the test equals the reference: the bit-identity case. Needs
                 --test-produced-by, and all quantities get this verdict (exit code 0)
    pass         the interval d +- 2 s lies inside (-L, +L)
    fail         the interval d +- 2 s lies wholly beyond +L or wholly beyond -L
    unresolved   everything else
"All quantities pass" needs no correction for the number of quantities: each one has to pass on its own. A
fail is one test out of K, so a fail "stands" only if it holds with the interval widened to the family-wise
level --alpha (0.05) over the full list of quantities (Bonferroni), also when --only selects fewer.
Power. A quantity can pass only if 2 s < L. With no true shift it passes with probability 2 Phi(L / s - 2) - 1,
which the tool gives per quantity. The target is 90%, reached for s <= L / 3.64.

Verdict, --mode generation (decision 0007), for generator summaries only: a quantity is "within" if
|d| <= 2 s and "beyond" otherwise. The verdict needs all 17 quantities: the 15 of the summaries and the two
per-run ones given with --extra. accepted: all 17 within. not accepted: one beyond. incomplete: none beyond
and a per-run quantity missing.

Exit code
    0  all pass or all identical / accepted
    1  a fail that stands at the family-wise level / not accepted
    2  no fail, some unresolved / incomplete
    3  invalid input
    4  fails, none of which stands at the family-wise level
With --only the exit code is never 0: a part of the list is not a pass of the gate.
"""
import argparse
import glob
import hashlib
import json
import math
import os
import statistics
import sys

import numpy as np
import pandas as pd

KEYS = ("run", "event_id", "gen_event", "gen_file", "event")
_T, _C = range(0, 9), range(9, 15)
DOWNSTREAM = (
    ["tracker_simhits", "tracker_simhit_de"] + ["tracker_simhits_det%d" % i for i in _T]
    + ["tracker_hits", "tracker_hit_channels"] + ["tracker_hits_det%d" % i for i in _T]
    + ["tracks", "tracks_hits", "tracks_matched", "tracks_matched_prompt", "truth_tracks", "truth_tracks_hits",
       "particles", "calo_cells", "calo_energy"]
    + ["calo_energy_det%d" % i for i in _C] + ["calo_cells_det%d" % i for i in _C]
    + ["calo_clusters", "calo_cluster_energy", "pfos", "pfo_energy", "pfos_charged", "pfo_energy_charged",
       "pfos_photon", "pfo_energy_photon", "pfos_neutral_hadron", "pfo_energy_neutral_hadron"])
GENERATION = ["stable", "central", "central_sumpt", "pt_1_2", "pt_2_5", "pt_5_10", "pt_10_20", "pt_20_50",
              "pt_50_inf", "eta_0_0.5", "eta_0.5_1", "eta_1_1.5", "eta_1.5_2.5", "eta_2.5_4", "eta_4_inf"]
PER_RUN = ["cross_section_per_run", "merging_survival_per_run"]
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


REF_FILES, TEST_FILES = {}, {}   # path -> SHA-256 of every input file, per side


def run_prints(df, order):
    """One fingerprint per run from all its values (not the run number), to find a run that copies another."""
    out = {}
    for run, g in df.groupby("run"):
        v = g.drop(columns=[c for c in ("run", "gen_file") if c in g.columns])
        v = v[sorted(v.columns)].sort_values(order).reset_index(drop=True).astype(float)
        out[run] = hashlib.sha256(pd.util.hash_pandas_object(v, index=False).to_numpy().tobytes()).hexdigest()
    return out


class Invalid(Exception):
    pass


def die(msg):
    print("invalid: " + msg, file=sys.stderr)
    sys.exit(3)


def load(paths, side="reference", produced_by=None):
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, "*.parquet"))) if os.path.isdir(p) else [p]
    if not files:
        die("no summary files in %s" % paths)
    for f in files:
        h = hashlib.sha256(open(f, "rb").read()).hexdigest()
        mine = REF_FILES if side == "reference" else TEST_FILES
        if h in mine.values():
            die("%s has the same content as %s: a file may be given once on one side"
                % (f, [k for k, v in mine.items() if v == h][0]))
        if side == "test" and h in REF_FILES.values():
            other = [k for k, v in REF_FILES.items() if v == h][0]
            if os.path.realpath(other) == os.path.realpath(f):
                die("%s is a file of the reference: the reference cannot be its own test" % f)
            # Equal summaries are written as equal bytes, so a bit-identical production cannot be told from a
            # copy of the reference by its content: the caller has to state where the test comes from.
            if not produced_by:
                die("%s has the same content as %s of the reference. If it is another production (the "
                    "bit-identity case), say where it comes from with --test-produced-by <job id or path>; "
                    "a copy of the reference is not a test" % (f, other))
        mine[f] = h
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    odd = [c for c in df.columns if c != "gen_file" and not (pd.api.types.is_integer_dtype(df[c].dtype)
                                                             or pd.api.types.is_float_dtype(df[c].dtype))]
    if odd:
        die("%s: columns %s are not numbers" % (paths, odd))
    num = df.select_dtypes("number")
    bad = [c for c in num.columns if not np.isfinite(num[c].to_numpy(float)).all()]
    if bad or df.isna().any().any():
        die("%s: missing or non-finite values in %s" % (paths, bad or list(df.columns[df.isna().any()])))
    return df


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
    for r, lo, hi in items:
        if lo < 0 or hi < lo:
            die("subset range %d:%d-%d is reversed or negative" % (r, lo, hi))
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
    se_scale = f_scale.std(ddof=1) / math.sqrt(len(f_scale))
    if not np.isfinite(scale) or not abs(scale) >= MIN_SIGNIFICANCE * se_scale or scale == 0:
        raise Invalid("divisor %.4g with standard error %.2g is not clearly away from zero" % (scale, se_scale))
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
    ap.add_argument("--expect-ref-runs", type=int, default=None)
    ap.add_argument("--expect-test-runs", type=int, default=None)
    ap.add_argument("--mode", choices=["equivalence", "generation"], default="equivalence")
    ap.add_argument("--threshold", type=float, default=0.001)
    ap.add_argument("--alpha", type=float, default=0.05, help="family-wise level for the statement that a fail stands")
    ap.add_argument("--only", nargs="*", default=None, help="quantities to test (default: all)")
    ap.add_argument("--extra", action="append", default=[], metavar="NAME:DIFF:SE",
                    help="with --weighted: a per-run quantity measured elsewhere (relative difference and its "
                         "standard error). NAME is cross_section_per_run or merging_survival_per_run")
    ap.add_argument("--test-produced-by", default=None, metavar="JOB_OR_PATH",
                    help="where the test sample was produced; recorded in the result, and required for a paired "
                         "test whose values all equal those of the reference")
    ap.add_argument("--result", default=None)
    a = ap.parse_args()
    if not (math.isfinite(a.threshold) and a.threshold > 0):
        die("--threshold must be finite and positive")
    if not 0 < a.alpha < 1:
        die("--alpha must be between 0 and 1")
    ref = load(a.ref)
    test = load(a.test, "test", a.test_produced_by)
    paired = not (a.unpaired or a.weighted)
    identical = False
    for name, df in (("reference", ref), ("test", test)):
        if a.weighted != ("w" in df.columns):
            die("%s: --weighted is for generator summaries (column w), and only for them" % name)
    if a.mode == "generation":
        if not a.weighted:
            die("--mode generation is the rule of decision 0007 for generator summaries: use --weighted")
        if a.only is not None:
            die("--mode generation needs the full list of quantities: --only is refused")
    if a.extra and not a.weighted:
        die("--extra is for the per-run quantities of a generation test")
    info = {"mode": a.mode, "paired": paired, "threshold": a.threshold, "reference_events": len(ref),
            "test_events": len(test), "test_produced_by": a.test_produced_by,
            "reference_files_sha256": REF_FILES, "test_files_sha256": TEST_FILES}

    if paired:
        for name, df in (("reference", ref), ("test", test)):
            if "gen_event" not in df.columns:
                die("%s has no gen_event column: make the summaries with event_summary.py --hepmc" % name)
        want = parse_subset(a)
        for name, df in (("reference", ref), ("test", test)):
            if "gen_file" not in df.columns:
                die("%s has no gen_file column: make the summaries again with event_summary.py --hepmc" % name)
        on = ["run", "gen_file", "gen_event"]
        # Exact equality is decided on the rows as given, replica by replica, before any averaging.
        num = sorted(c for c in ref.columns if c not in KEYS)
        if sorted(c for c in test.columns if c not in KEYS) != num:
            identical = False
        else:
            both = test[on + num].merge(ref[on + num], on=on, how="left", suffixes=("", "__ref"))
            identical = all(np.array_equal(both[c].to_numpy(float), both[c + "__ref"].to_numpy(float)) for c in num)
        if a.average_test_replicas:
            n = test.groupby(on).size()
            if n.nunique() != 1:
                die("test: events have %d to %d replicas, not the same number" % (n.min(), n.max()))
            info["test_replicas"] = int(n.iloc[0])
            test = test.drop(columns=[c for c in ("event_id",) if c in test.columns]).groupby(on, as_index=False).mean()
        for name, df in (("reference", ref), ("test", test)):
            if df.duplicated(["run", "gen_event"]).any():
                die("%s: %d rows repeat an event of a run" % (name, int(df.duplicated(["run", "gen_event"]).sum())))
        have = set(zip(test.run.astype(int), test.gen_event.astype(int)))
        if have != want:
            die("test does not hold the declared subset: %d declared events missing, %d events not declared"
                % (len(want - have), len(have - want)))
        inref = set(zip(ref.run.astype(int), ref.gen_event.astype(int)))
        if want - inref:
            die("%d declared events are not in the reference" % len(want - inref))
        files_ref = set(zip(ref.run.astype(int), ref.gen_file))
        other = set(zip(test.run.astype(int), test.gen_file)) - files_ref
        if other:
            die("runs %s of the test were read from another generator file than in the reference"
                % sorted({r for r, _ in other}))
        info["reference_events"] = len(ref)
        ref = test[on].merge(ref, on=on, how="left", validate="one_to_one").reset_index(drop=True)
        test = test.reset_index(drop=True)
        if ref.isna().any().any() or not ((ref.run.to_numpy() == test.run.to_numpy()).all()
                                          and (ref.gen_event.to_numpy() == test.gen_event.to_numpy()).all()):
            die("internal: reference and test rows are not aligned")
        if identical and not a.test_produced_by:
            die("the test equals the reference in every value. If it is another production (the bit-identity "
                "case), say where it comes from with --test-produced-by <job id or path>; a copy of the "
                "reference is not a test")
        info["matched_events"] = len(test)
        info["subset_events"] = len(want)
    else:
        if a.expect_ref_events is None or a.expect_test_events is None:
            die("an unpaired test needs --expect-ref-events and --expect-test-events")
        if len(ref) != a.expect_ref_events or len(test) != a.expect_test_events:
            die("reference has %d events (declared %d), test has %d (declared %d)"
                % (len(ref), a.expect_ref_events, len(test), a.expect_test_events))
        if a.expect_ref_runs is None or a.expect_test_runs is None:
            die("an unpaired test needs --expect-ref-runs and --expect-test-runs")
        ev = "event" if a.weighted else "event_id"
        for name, df, runs in (("reference", ref, a.expect_ref_runs), ("test", test, a.expect_test_runs)):
            if "run" not in df.columns or ev not in df.columns:
                die("%s has no run and %s columns" % (name, ev))
            if df.run.nunique() != runs:
                die("%s has %d runs, declared %d" % (name, df.run.nunique(), runs))
            if df.duplicated(["run", ev]).any():
                die("%s: %d rows repeat an event of a run" % (name, int(df.duplicated(["run", ev]).sum())))
        prints = {}
        for name, df in (("reference", ref), ("test", test)):
            for run, h in run_prints(df, ev).items():
                if h in prints:
                    die("run %s of the %s holds the same events and values as run %s of the %s"
                        % (run, name, prints[h][1], prints[h][0]))
                prints[h] = (name, run)
        info["reference_runs"], info["test_runs"] = a.expect_ref_runs, a.expect_test_runs

    # the quantities: a fixed list, whatever the reference holds
    if a.weighted:
        plan = [(q, "ratio", ("w_" + q, "w")) for q in GENERATION]
    else:
        plan = [(c, "mean", (c,)) for c in DOWNSTREAM]
        plan += [(n, "ratio", (num, den)) for n, num, den in RATIOS]
        plan += [(n, "bias", (num, den, w)) for n, num, den, w in BIASES]
    full = len(plan) + (len(PER_RUN) if a.weighted else 0)
    if a.only is not None:
        known = {p[0] for p in plan}
        unknown = [q for q in a.only if q not in known]
        if unknown or not a.only:
            die("--only selects nothing or names quantities that do not exist: %s" % unknown)
        plan = [p for p in plan if p[0] in a.only]

    rows, bad = [], []
    for name, kind, cols in plan:
        try:
            if kind == "mean":
                tr, fr = mean_inf(ref, cols[0])
                tt, ft = mean_inf(test, cols[0])
                d, s = shift(tr, fr, tt, ft, tr, fr, paired)
            elif kind == "ratio":
                tr, fr = ratio_inf(ref, *cols)
                tt, ft = ratio_inf(test, *cols)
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
    given = set()
    for x in a.extra:
        try:
            n, d, s = x.split(":")
            if n not in PER_RUN or n in given:
                raise ValueError
            given.add(n)
            d, s = float(d), float(s)
            if not (np.isfinite(d) and np.isfinite(s) and s >= 0):
                raise ValueError
        except ValueError:
            die("--extra %r is not NAME:DIFF:SE with one of the names %s, each once, a finite difference "
                "and a non-negative standard error" % (x, PER_RUN))
        rows.append({"quantity": n, "kind": "given", "reference": None, "test": None, "rel_diff": d, "std_err": s})
    if bad:
        for b in bad:
            print("invalid: " + b, file=sys.stderr)
        die("%d of %d quantities gave no valid result" % (len(bad), len(plan)))

    L, K = a.threshold, len(rows)
    nd = statistics.NormalDist()
    # the family is the full list, also with --only: the same measurement gets the same statement
    tail = a.alpha / (2 * full)
    if not tail > 0:
        die("--alpha is too small for %d quantities" % full)
    zf = -nd.inv_cdf(tail)
    info.update({"quantities": K, "quantities_of_the_full_list": full, "alpha": a.alpha, "familywise_z": zf})
    for x in rows:
        d, s = x["rel_diff"], x["std_err"]
        x["two_se"] = 2 * s
        x["interval"] = [d - 2 * s, d + 2 * s]
        if a.mode == "generation":
            x["verdict"] = "within" if abs(d) <= 2 * s else "beyond"
        else:
            x["verdict"] = ("identical" if identical and d == 0 and s == 0 else "pass" if abs(d) + 2 * s < L
                            else "fail" if abs(d) - 2 * s > L else "unresolved")
            x["fail_stands_familywise"] = bool(abs(d) - zf * s > L)
            x["pass_probability_at_zero_shift"] = 1.0 if s == 0 else max(0.0, 2 * nd.cdf(L / s - 2) - 1)
    names = ("within", "beyond") if a.mode == "generation" else ("identical", "pass", "fail", "unresolved")
    n = {v: sum(x["verdict"] == v for x in rows) for v in names}
    info.update(n)
    head = "reference %d events, test %d events, " % (info["reference_events"], info["test_events"])
    print(head + ("paired on %d events" % info["matched_events"] if paired else
                  "unpaired, %d and %d runs" % (info["reference_runs"], info["test_runs"])))
    print("%-28s %14s %14s %11s %11s %11s  %s" % ("quantity", "reference", "test", "diff %", "std err %", "2 se %", "verdict"))
    for x in rows:
        r = "%14s %14s" % ("", "") if x["reference"] is None else "%14.6g %14.6g" % (x["reference"], x["test"])
        print("%-28s %s %+11.4f %11.4f %11.4f  %s" % (x["quantity"], r, 100 * x["rel_diff"], 100 * x["std_err"],
              100 * x["two_se"], x["verdict"]))
    if K != full:
        print("%d of the %d quantities of the full list were tested" % (K, full))
    if a.mode == "generation":
        result = "not accepted" if n["beyond"] else "accepted" if K == full else "incomplete"
        info["result"] = result
        info["missing"] = [q for q in PER_RUN if q not in given]
        print("generation rule (two standard errors): %d within, %d beyond, %d of %d quantities: %s"
              % (n["within"], n["beyond"], K, full, result))
        code = {"accepted": 0, "not accepted": 1, "incomplete": 2}[result]
    else:
        stands = sum(x["verdict"] == "fail" and x["fail_stands_familywise"] for x in rows)
        info["fail_stands_familywise"] = stands
        can = sum(x["two_se"] < L for x in rows)
        p90 = sum(x["pass_probability_at_zero_shift"] >= 0.9 for x in rows)
        info["resolvable"] = can
        info["pass_probability_at_least_0.9_at_zero_shift"] = p90
        print("threshold %.3g%%: %d identical, %d pass, %d fail (%d stand at family-wise %.2g over %d quantities), %d unresolved"
              % (100 * L, n["identical"], n["pass"], n["fail"], stands, a.alpha, full, n["unresolved"]))
        print("power: %d of %d have 2 se below the threshold; %d of %d would pass with probability 0.9 at zero true shift"
              % (can, K, p90, K))
        if identical and n["identical"] == K:
            print("identical: every paired value of the test equals the reference (%d events, produced by %s)"
                  % (info["matched_events"], a.test_produced_by))
        identical = identical and n["identical"] == K
        info["all_identical"] = identical
        code = 1 if stands else 4 if n["fail"] else 2 if n["unresolved"] or K != full else 0
    if a.result:
        with open(a.result, "w") as f:
            json.dump({"info": info, "quantities": rows}, f, indent=1)
    return code


if __name__ == "__main__":
    sys.exit(main())
