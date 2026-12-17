#!/usr/bin/env python3
"""A paired acceptance test for generation builds: the new build against an accepted build, same seeds, same job.

    gen_paired_rule.py --plan FIRST:COUNT... --a PACK_DIR... --sa SUMMARY_GLOB... --b PACK_DIR... --sb SUMMARY_GLOB...
                       [--result out.json]

--plan is the manifest of planned seeds, one FIRST:COUNT per pack as gen_pack.sh assigns them (seed = first seed + run
index). Both builds are checked against it before any statistics. The comparison is "incomplete" and gets no verdict
if a planned seed is missing or failed in either build (also when it is missing in both), a run has a seed outside the
plan, a summary does not match its run, one of the 17 inputs or the weight sum of a run is not finite or not positive, there are
fewer than --min-pairs pairs (zero included), or a quantity has a constant nonzero difference. Statistics of an
incomplete comparison are computed on the complete pairs and are exploratory.

PACK_DIR holds run_<k>/run.json. SUMMARY_GLOB is the matching per-run summary with %k for the run index (as in
gen_false_rejection.py). Runs of the two builds are paired by seed. For each run and each of the 17 quantities of
decision 0007 the difference d = log(B / A) is formed, which changes sign when the builds are exchanged; the 15 ratio quantities are sum(w x) / sum(w) of the
run, the cross-section is the FxFx value as printed scaled to 17,500 requested events, the survival is events out
over events requested. The statistic is t = mean(d) / (sd(d) / sqrt(n)) per quantity and T = max |t| over the 17.
Its 95% point under "same physics" comes from flipping the sign of whole runs at random (the 17 differences of a run
keep their correlations); this assumes that the vector of differences of a run is symmetric about zero when the
physics is the same. The limit is estimated for each comparison. The p-value counts the observed statistic among the
flips. The verdict is "accepted" if p > 0.05 and "not accepted" otherwise. The 5% is a nominal rate per comparison: it
assumes that the differences of a run are symmetric about zero when the physics is the same, and that the pairs are
independent. The marginal detection probability for a shift s in one quantity uses the observed standard
error of that quantity and the limit, in the normal approximation; it is a plug-in estimate, not a measured power.
"""
import argparse, glob, json, math, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from physics_gate import GENERATION, PER_RUN
ap = argparse.ArgumentParser()
for s in "ab":
    ap.add_argument("--" + s, nargs="+", required=True); ap.add_argument("--s" + s, nargs="+", required=True)
ap.add_argument("--plan", nargs="+", required=True, help="FIRST:COUNT per pack")
ap.add_argument("--flips", type=int, default=200000); ap.add_argument("--shifts", type=float, nargs="+", default=[0.005, 0.01])
ap.add_argument("--min-pairs", type=int, default=48); ap.add_argument("--result"); a = ap.parse_args(); rng = np.random.default_rng(11)
Q = GENERATION + PER_RUN
plan = sorted({int(f) + k for p in a.plan for f, c in [p.split(":")] for k in range(int(c))})
problems = []; seen = {"A": set(), "B": set()}
def runs(packs, sums, name):
    out = {}
    for p, pat in zip(packs, sums, strict=True):
        for f in sorted(glob.glob(p + "/run_*/run.json")):
            j = json.load(open(f)); k = int(f.split("/run_")[-1].split("/")[0]); s = j["seed"]; seen[name].add(s)
            if s not in plan: problems.append("%s: seed %d is not in the plan" % (name, s)); continue
            if s in out: problems.append("%s: seed %d twice" % (name, s)); continue
            if j["rc"] != 0 or not j["events_out"]: problems.append("%s: seed %d failed" % (name, s)); continue
            sp = pat.replace("%k", str(k))
            if not os.path.exists(sp): problems.append("%s: seed %d has no summary" % (name, s)); continue
            d = pd.read_parquet(sp)
            if len(d) != j["events_out"]: problems.append("%s: seed %d summary has %d events, run %d" % (name, s, len(d), j["events_out"])); continue
            r = np.array([d["w_" + q].sum() / d["w"].sum() for q in GENERATION]
                         + [j["fxfx_xs_pb_as_printed"][0] * j["events_requested"] / 17500.0, j["events_out"] / j["events_requested"]])
            if not (np.isfinite(r).all() and (r > 0).all() and d["w"].sum() > 0):
                problems.append("%s: seed %d has an input that is not finite or not positive" % (name, s)); continue
            out[s] = r
    return out
A, B = runs(a.a, a.sa, "A"), runs(a.b, a.sb, "B")
problems += ["%s: planned seed %d missing" % (name, s) for name in "AB" for s in plan if s not in seen[name]]
seeds = [s for s in plan if s in A and s in B]; n = len(seeds)
if n < a.min_pairs: problems.append("%d pairs, fewer than %d" % (n, a.min_pairs))
out = {"plan": len(plan), "pairs": n, "difference": "log(B / A)", "problems": problems}
if n < 3:
    out["verdict"] = "incomplete"; print(json.dumps(out, indent=1))
    if a.result: json.dump(out, open(a.result, "w"), indent=1)
    sys.exit(0)
D = np.log(np.array([B[s] / A[s] for s in seeds]))
m, se = D.mean(0), D.std(0, ddof=1) / math.sqrt(n)
problems += ["%s: constant nonzero difference" % q for q, x, e in zip(Q, m, se) if e == 0 and x != 0]
with np.errstate(divide="ignore", invalid="ignore"):
    t = np.where(se > 0, m / se, 0.0)
# sign flips of whole runs: the distribution of max |t| when the two builds have the same physics
T = np.empty(a.flips); C = D  # the flips act on the observed differences
for i in range(0, a.flips, 5000):
    k = min(5000, a.flips - i); S = rng.choice((-1.0, 1.0), (k, n))
    M = S @ C / n; V = np.einsum("kn,nq->kq", S ** 2, C ** 2) / n - M ** 2
    sd = np.sqrt(np.clip(V * n / (n - 1), 0, None)) / math.sqrt(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        T[i:i + k] = np.nanmax(np.where(sd > 0, np.abs(M) / sd, 0.0), 1)
tobs = float(np.max(np.abs(t))); pval = (1 + int((T >= tobs).sum())) / (a.flips + 1)
c95 = float(np.quantile(T, 0.95)); z = lambda x: 0.5 * math.erfc(-x / math.sqrt(2))
power = {q: {"%g" % s: (round(z(s / e - c95) + z(-s / e - c95), 3) if e > 0 else None) for s in a.shifts} for q, e in zip(Q, se)}
verdict = "incomplete" if problems else ("accepted" if pval > 0.05 else "not accepted")
out |= {"threshold_5_percent": round(c95, 3), "max_abs_t": round(tobs, 3), "argmax": Q[int(np.argmax(np.abs(t)))],
       "p_value": round(pval, 4), "verdict": verdict, "problems": problems,
       "quantities": {q: {"mean_log_ratio": round(float(x), 6), "std_err": round(float(e), 6), "t": round(float(y), 3)} for q, x, e, y in zip(Q, m, se, t)},
       "marginal_detection_probability_for_a_shift_in_one_quantity": power,
       "smallest_shift_at_the_limit": {q: round(float(c95 * e), 6) for q, e in zip(Q, se)}}
print(json.dumps(out, indent=1))
if a.result: json.dump(out, open(a.result, "w"), indent=1)
