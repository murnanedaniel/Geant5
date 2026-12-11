#!/usr/bin/env python3
"""Compare the merged samples of two generator versions (results of gen_version_post.sh).

    gen_version_compare.py <obs dir old> <obs dir new> [--out table.json]

Every observable is a sum of signed weights, so it is a cross-section in pb. The weights of a run add up to its cross-section, and a
sample is the mean of its runs. Errors come from the spread between runs (bootstrap over runs, 400 samples, fixed seed), so the
correlation inside a run is in. For every quantity: rate in pb for both, the ratio new/old of the rates, and the ratio of the shares (rate over
merged cross-section), which compares shapes only.
"""
import argparse, glob, gzip, json, os, re
import numpy as np

COL = "w nj pt1 pt2 pt3 pt4 ht drmin nadd add1 add2 add3 adddr ptt pta pttt mtt nch nchall".split()
C = {k: i for i, k in enumerate(COL)}


def quantities(d):
    g = lambda k: d[:, C[k]]
    q = {"merged cross-section": np.ones(len(d), bool)}
    for n in range(0, 9): q["jets = %d" % n if n < 8 else "jets >= 8"] = (g("nj") == n) if n < 8 else (g("nj") >= 8)
    for n in range(0, 5): q["additional jets = %d" % n if n < 4 else "additional jets >= 4"] = (g("nadd") == n) if n < 4 else (g("nadd") >= 4)
    for j, cuts in (("pt1", (200, 300, 500)), ("pt2", (150, 200, 300)), ("pt3", (100, 150, 200)), ("pt4", (60, 100, 150)),
                    ("add1", (50, 100, 200, 300)), ("add2", (50, 100, 200)), ("ht", (500, 800, 1200)), ("ptt", (200, 300, 500)),
                    ("pttt", (50, 100, 200, 300)), ("mtt", (600, 800, 1200))):
        name = {"pt1": "leading jet pT", "pt2": "second jet pT", "pt3": "third jet pT", "pt4": "fourth jet pT", "add1": "leading additional jet pT",
                "add2": "second additional jet pT", "ht": "HT", "ptt": "top pT", "pttt": "pT(tt)", "mtt": "m(tt)"}[j]
        for c in cuts: q["%s > %d" % (name, c)] = g(j) > c
    for lo, hi in ((0.0, 0.6), (0.6, 0.8), (0.8, 1.0), (1.0, 1.5), (1.5, 9.0)):
        q["closest jets dR %.1f-%.1f" % (lo, hi)] = (g("drmin") >= lo) & (g("drmin") < hi)
        q["closest additional jets dR %.1f-%.1f" % (lo, hi)] = (g("adddr") >= lo) & (g("adddr") < hi)
    for lo, hi in ((0, 100), (100, 150), (150, 200), (200, 1000)): q["charged particles %d-%d" % (lo, hi)] = (g("nch") >= lo) & (g("nch") < hi)
    return q


def load(d):
    runs, neg = [], []
    names = None
    means = {"mean charged, central": "nch", "mean charged, all": "nchall"}
    extra, mult, req, cpu = [], [], [], []
    for f in sorted(glob.glob(d + "/obs_*.txt.gz")):
        a = np.loadtxt(gzip.open(f, "rt"), ndmin=2)
        j = json.load(open(d + "/run_%s.json" % re.search(r"obs_(\d+)", f).group(1)))
        w = a[:, 0]
        q = quantities(a)
        names = list(q)
        runs.append([w[q[k]].sum() for k in names])
        extra.append([(w * a[:, C[c]]).sum() for c in means.values()])
        neg.append([(w < 0).sum(), len(w)])
        req.append([j["events_lhe"], j["events_out"]])
        cpu.append(j["time_v"].get("user_s", 0) + j["time_v"].get("sys_s", 0))
        s = [l for l in open(d + "/signs_%s.txt" % re.search(r"obs_(\d+)", f).group(1)) if l.startswith("{")]
        c = {}
        for n, typ, sign, v in json.loads(s[-1])["counts"]:
            c.setdefault(n, [0, 0])[sign] += v
        mult.append([[c.get(n, [0, 0])[0], c.get(n, [0, 0])[1]] for n in (0, 1, 2)])
    return names, np.array(runs), list(means), np.array(extra), np.array(neg), np.array(mult), np.array(req), np.array(cpu)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("old"); ap.add_argument("new"); ap.add_argument("--out")
    a = ap.parse_args()
    S = [load(a.old), load(a.new)]
    rng = np.random.default_rng(20261211)
    B = []
    for names, r, mn, ex, neg, mult, req, cpu in S:
        n = len(r); idx = np.vstack([np.arange(n)[None], rng.integers(0, n, (400, n))])
        R = r[idx].mean(1); E = ex[idx].mean(1) / R[:, :1]; N = neg[idx].sum(1); M = mult[idx].sum(1).astype(float); Q = req[idx].sum(1)
        f = N[:, 0] / N[:, 1]
        sg = M[:, :, 0] - M[:, :, 1]
        sm = sg / sg.sum(1, keepdims=True) * R[:, :1]
        cols = {("rate", k): R[:, i] for i, k in enumerate(names)}
        cols |= {("share", k): R[:, i] / R[:, 0] for i, k in enumerate(names) if i}
        cols |= {("mean", k): E[:, i] for i, k in enumerate(mn)}
        cols[("number", "negative fraction after merging")] = f
        cols[("number", "power (1-2f)^2")] = (1 - 2 * f) ** 2
        cols[("number", "merged / parton events")] = Q[:, 1] / Q[:, 0]
        cols[("number", "CPU s per merged event")] = cpu[idx].sum(1) / Q[:, 1]
        for i in (0, 1, 2):
            cols[("rate", "partons at NLO = %d" % i)] = sm[:, i]
            cols[("number", "negative fraction, %d partons" % i)] = M[:, i, 1] / M[:, i].sum(1)
        B.append(cols)
        print("runs", n, "merged events", int(N[0, 1]))
    out = []
    print("%-8s %-40s %12s %9s %12s %9s %8s %7s %6s" % ("kind", "quantity", "old", "+-", "new", "+-", "new/old", "+-", "pull"))
    for k in B[0]:
        x, y = B[0][k], B[1][k]
        ok = x[0] != 0
        z = y / np.where(x == 0, np.nan, x)
        e = np.nanstd(z[1:]) if ok else float("nan")
        row = dict(kind=k[0], quantity=k[1], old=x[0], old_err=x[1:].std(), new=y[0], new_err=y[1:].std(), ratio=z[0] if ok else None, ratio_err=e)
        out.append(row)
        print("%-8s %-40s %12.5g %9.2g %12.5g %9.2g %8.3f %7.3f %6.1f" % (k[0], k[1], x[0], row["old_err"], y[0], row["new_err"], z[0], e, (z[0] - 1) / e if e else 0))
    if a.out: json.dump(out, open(a.out, "w"), indent=0)


main()
