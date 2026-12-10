#!/usr/bin/env python3
"""How often decision 0007 rejects a generation build that has the physics of the reference.

    gen_false_rejection.py --ref SUMMARIES --test SUMMARIES --packs PACK_DIR... --r1-xs FILE --r1-merged FILE [--result out.json]

The 17 differences d / s of the gate are drawn from a normal distribution with mean zero, unit width and the correlations of
the quantities. A draw is rejected if one of the 17 is beyond the threshold. The correlations come from
  the 15 ratio quantities   influence values sum(w x) / sum(w) per event, in the reference and in the test sample
  the 2 per-run quantities  the test runs (with each other and with the 15) and the Release 1 runs (with each other)
The correlation of the two per-run reference values with the 15 reference values is left out: they come from 199 runs, the
15 from 1,280 events of 80 of them. Each part enters with its share of the variance of the difference, so the result
depends on the size of the test sample. --packs are the run directories of the test sample, 17,500 requested events each,
in the order of the run numbers in the summaries: files are matched by their number of events.
As a check, the gate is replayed on runs drawn with replacement from both samples. The differences are centred on those of the
full samples. The errors of the 15 are those of the gate (events taken as independent), the errors of the per-run
quantities are estimated anew in every draw, and packs of 16 runs are combined as in gen_per_run.py, with both weightings.
"""
import argparse, glob, json, math, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from physics_gate import GENERATION, PER_RUN
ap = argparse.ArgumentParser()
ap.add_argument("--ref", required=True); ap.add_argument("--test", nargs="+", required=True, help="summary directories or globs, one per pack")
ap.add_argument("--packs", nargs="+", required=True); ap.add_argument("--r1-xs", required=True); ap.add_argument("--r1-merged", required=True)
ap.add_argument("--runs", type=int, nargs="+", default=[16, 48, 96]); ap.add_argument("--draws", type=int, default=400000); ap.add_argument("--result")
a = ap.parse_args(); rng = np.random.default_rng(7)
def run_table(files):
    """Per run: sum of w, sums of w x for the 15 quantities, number of events; and the events themselves."""
    T, E = [], []
    for f in files:
        d = pd.read_parquet(f); x = d[["w"] + ["w_" + q for q in GENERATION]].to_numpy(float); T.append(np.append(x.sum(0), len(d))); E.append(x)
    return np.array(T), np.concatenate(E)
def influence(x):
    r = x[:, 1:16].sum(0) / x[:, 0].sum(); return (x[:, 1:16] - x[:, :1] * r) / x[:, 0].mean() / r
fr = sorted(glob.glob(a.ref + "/*.parquet")); Tr, Er = run_table(fr)
ft, xs, sv = [], [], []
for pat, p in zip(a.test, a.packs, strict=True):
    for k in range(len(glob.glob(p + "/run_*/run.json"))):
        j = json.load(open("%s/run_%d/run.json" % (p, k))); f = pat.replace("%k", str(k))
        if j["events_requested"] != 17500: sys.exit("%s: not a run of 17,500 events" % p)
        ft.append(f); xs.append(j["fxfx_xs_pb_as_printed"][0]); sv.append(j["events_out"])
Tt, Et = run_table(ft); xs, sv = np.array(xs), np.array(sv, float)
if not (Tt[:, 16] == sv).all(): sys.exit("summaries and runs do not match")
r1 = np.stack([np.loadtxt(a.r1_xs), np.loadtxt(a.r1_merged)], 1)
It, Ir = influence(Et), influence(Er); Ct, Cr = np.cov(It.T), np.cov(Ir.T)          # covariance per event, relative
edge = np.cumsum(np.append(0, Tt[:, 16])).astype(int); per = np.array([It[i:j].mean(0) for i, j in zip(edge[:-1], edge[1:])])
B = np.column_stack([per, xs / xs.mean() - 1, sv / sv.mean() - 1]); Cb = np.corrcoef(B.T)   # per run, 17 quantities
n_run = sv.mean(); vt = np.append(np.diag(Ct) / n_run, B[:, 15:].var(0, ddof=1))        # variance of one test run
vr = np.append(np.diag(Cr) / len(Er), (r1 / r1.mean(0)).var(0, ddof=1) / len(r1)); cr2 = np.corrcoef(r1.T)[0, 1]
Kt = Cb.copy(); Kt[:15, :15] = np.corrcoef(It.T); Kr = np.eye(17); Kr[:15, :15] = np.corrcoef(Ir.T); Kr[15, 16] = Kr[16, 15] = cr2
out = {"test_runs_for_correlations": len(ft), "reference_runs": len(fr), "quantities": GENERATION + PER_RUN, "correlation_test": np.round(Kt, 3).tolist(),
       "ratio_of_run_to_event_errors": dict(zip(GENERATION, np.round(np.sqrt(per.var(0, ddof=1) / (np.diag(Ct) / n_run)), 2).tolist())), "by_runs": {}}
for n in a.runs:
    s = np.sqrt(vt / n + vr); C = (Kt * np.sqrt(np.outer(vt, vt)) / n + Kr * np.sqrt(np.outer(vr, vr))) / np.outer(s, s)
    w, v = np.linalg.eigh(C); z = np.abs(rng.standard_normal((a.draws, 17)) @ (v * np.sqrt(np.clip(w, 0, None))).T); m = z.max(1)
    # replay of the gate on drawn runs
    q = lambda T: T[:, :, 1:16].sum(1) / T[:, :, :1].sum(1); D = []
    for _ in range(20):
        i, j, l = rng.integers(0, len(ft), (500, n)), rng.integers(0, len(fr), (500, len(fr))), rng.integers(0, len(r1), (500, len(r1)))
        Z = [(q(Tt[i]) / q(Tr[j]) - q(Tt[None]) / q(Tr[None])) / s[:15]]; P = {"inverse-variance": [], "events": []}
        for c, u in ((0, xs), (1, sv)):
            g = u[i].reshape(500, n // 16, 16); mu, se = g.mean(2), g.std(2, ddof=1) / 4; rm, rs = r1[l, c].mean(1), r1[l, c].std(1, ddof=1) / math.sqrt(len(r1))
            for how in P:
                W = 1 / se ** 2 if how == "inverse-variance" else np.ones_like(se); m1 = (W * mu).sum(1) / W.sum(1); s1 = np.sqrt((W ** 2 * se ** 2).sum(1)) / W.sum(1)
                d = m1 / rm - 1; e = m1 / rm * np.hypot(s1 / m1, rs / rm); P[how].append((d - (u.mean() / r1[:, c].mean() - 1)) / e)
        D.append({how: np.column_stack(Z + P[how]) for how in P})
    b = {how: np.abs(np.concatenate([x[how] for x in D])) for how in D[0]}
    out["by_runs"][n] = {"reject_at_2_se": round(float((m > 2).mean()), 4), "expected_number_beyond": round(float((z > 2).sum(1).mean()), 3), "smallest_eigenvalue": round(float(w.min()), 4),
        "replay_reject_at_2_se": {h: round(float((x > 2).any(1).mean()), 4) for h, x in b.items()}, "replay_threshold_for_5_percent": {h: round(float(np.quantile(x.max(1), 0.95)), 2) for h, x in b.items()},
        "replay_cross_section_alone": {h: round(float((x[:, 15] > 2).mean()), 4) for h, x in b.items()}, "threshold_for_5_percent": round(float(np.quantile(m, 0.95)), 3),
        "threshold_for_1_percent": round(float(np.quantile(m, 0.99)), 3), "independent_quantities": round(1 - (math.erf(2 / math.sqrt(2))) ** 17, 4)}
print(json.dumps({k: v for k, v in out.items() if k != "correlation_test"}, indent=1))
if a.result: json.dump(out, open(a.result, "w"), indent=1)
