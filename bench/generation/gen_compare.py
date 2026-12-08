#!/usr/bin/env python3
"""Physics check of a generation change: is the new sample statistically the same as the reference?

Inputs are files of gen_observables (one line per event: weight n_jets pt_top pt_antitop pt_ttbar
ht n_jets_30_4p5) and, for the cross-section, the FxFx cross-sections per run as MadGraph prints them.
Shapes are compared with weighted, normalised histograms (signed NLO weights; the error of a bin is
sqrt(sum w^2)), by a chi2 over the bins with enough entries, and by the weighted mean with its error.

  gen_compare.py --ref <obs files...> --new <obs files...> --ref-xs <file> --new-xs <file> --result <json>
"""
import argparse
import json
import math

import numpy as np
from scipy import stats

ap = argparse.ArgumentParser()
ap.add_argument("--ref", nargs="+", required=True)
ap.add_argument("--new", nargs="+", required=True)
ap.add_argument("--ref-xs", required=True, help="one FxFx cross-section per run per line (reference)")
ap.add_argument("--new-xs", required=True)
ap.add_argument("--ref-survival", help="events after merging per run, one per line (reference)")
ap.add_argument("--new-survival", help="events after merging per run, one per line (new)")
ap.add_argument("--events-per-run", type=float, default=17500)
ap.add_argument("--result", required=True)
a = ap.parse_args()


def load(files):
    rows = []
    for f in files:
        for line in open(f):
            p = line.split()
            if len(p) != 7:
                continue
            try:
                rows.append([float(x) for x in p])
            except ValueError:
                continue
    return np.array(rows)


R, N = load(a.ref), load(a.new)
out = {"events": {"reference": int(len(R)), "new": int(len(N))}}


def wmean(x, w):
    sw = w.sum()
    m = (w * x).sum() / sw
    # Error of a ratio of sums over independent events (delta method).
    var = ((w * (x - m)) ** 2).sum() / sw ** 2
    return m, math.sqrt(var)


def compare(name, col, edges, min_entries=100):
    x_r, w_r, x_n, w_n = R[:, col], np.sign(R[:, 0]), N[:, col], np.sign(N[:, 0])
    sel_r, sel_n = x_r >= 0, x_n >= 0
    x_r, w_r, x_n, w_n = x_r[sel_r], w_r[sel_r], x_n[sel_n], w_n[sel_n]
    hr, _ = np.histogram(x_r, edges, weights=w_r)
    hn, _ = np.histogram(x_n, edges, weights=w_n)
    er, _ = np.histogram(x_r, edges, weights=w_r ** 2)
    en, _ = np.histogram(x_n, edges, weights=w_n ** 2)
    cr, _ = np.histogram(x_r, edges)
    cn, _ = np.histogram(x_n, edges)
    sr, sn = w_r.sum(), w_n.sum()
    fr, fn = hr / sr, hn / sn
    vr, vn = er / sr ** 2, en / sn ** 2
    use = (cr >= min_entries) & (cn >= min_entries)
    pull = (fn - fr) / np.sqrt(vr + vn)
    chi2 = float((pull[use] ** 2).sum())
    ndf = int(use.sum()) - 1  # both normalised to one
    mr, smr = wmean(x_r, w_r)
    mn, smn = wmean(x_n, w_n)
    out[name] = {
        "bin_edges": [float(e) for e in edges], "fraction_reference": fr.tolist(), "fraction_new": fn.tolist(),
        "fraction_error_reference": np.sqrt(vr).tolist(), "fraction_error_new": np.sqrt(vn).tolist(),
        "pulls": [round(float(p), 2) for p in pull], "bins_used": int(use.sum()),
        "chi2": round(chi2, 2), "ndf": ndf, "p_value": round(float(stats.chi2.sf(chi2, ndf)), 4),
        "mean_reference": [round(mr, 4), round(smr, 4)], "mean_new": [round(mn, 4), round(smn, 4)],
        "mean_difference_relative": round((mn - mr) / mr, 5),
        "mean_difference_relative_error": round(math.hypot(smr, smn) / mr, 5),
    }


compare("n_jets_pt25_eta2p5", 1, np.arange(-0.5, 15.5, 1.0))
compare("n_jets_pt30_eta4p5", 6, np.arange(-0.5, 15.5, 1.0))
compare("pt_top", 2, np.array([0, 25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400, 500, 700, 1000, 3000.]))
compare("pt_antitop", 3, np.array([0, 25, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400, 500, 700, 1000, 3000.]))
compare("pt_ttbar", 4, np.array([0, 10, 20, 30, 40, 60, 80, 100, 150, 200, 300, 500, 3000.]))


def runs(path):
    return np.array([float(l) for l in open(path) if l.strip()])


for key, fr_, fn_ in (("fxfx_cross_section_as_printed", a.ref_xs, a.new_xs),
                      ("events_after_merging_per_run", a.ref_survival, a.new_survival)):
    if not fr_ or not fn_:
        continue
    r, n = runs(fr_), runs(fn_)
    t = stats.ttest_ind(r, n, equal_var=False)
    out[key] = {"runs_reference": len(r), "runs_new": len(n),
                "mean_reference": float(r.mean()), "sem_reference": float(r.std(ddof=1) / math.sqrt(len(r))),
                "mean_new": float(n.mean()), "sem_new": float(n.std(ddof=1) / math.sqrt(len(n))),
                "sd_per_run_reference": float(r.std(ddof=1)), "sd_per_run_new": float(n.std(ddof=1)),
                "relative_difference": float(n.mean() / r.mean() - 1),
                "relative_difference_error": float(math.hypot(r.std(ddof=1) / math.sqrt(len(r)),
                                                              n.std(ddof=1) / math.sqrt(len(n))) / r.mean()),
                "welch_t": round(float(t.statistic), 3), "p_value": round(float(t.pvalue), 4)}
json.dump(out, open(a.result, "w"), indent=1)
summary = {k: ({kk: v[kk] for kk in ("chi2", "ndf", "p_value", "mean_difference_relative",
                                      "mean_difference_relative_error")} if "chi2" in v else v)
           for k, v in out.items()}
print(json.dumps(summary, indent=1))
