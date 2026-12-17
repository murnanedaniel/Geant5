#!/usr/bin/env python3
"""Power of the acceptance rules of docs/plan/generation_gate_rule.md for a shift in one quantity.

    gen_rule_power.py --gate GATE.json --paired PAIRED.json --packs PACK_DIR... --sums SUMMARY_GLOB... [--result out.json]

GATE.json: a decision-0007 gate result against Release 1 (its standard errors). PAIRED.json: output of gen_paired_rule.py
(its standard errors and limit). PACK_DIR and SUMMARY_GLOB: the runs of one build, for the standard error of an unpaired
comparison of two such samples with independent seeds (sqrt(2) times the error of the mean of one). Normal approximation.
"""
import argparse, glob, json, math, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from physics_gate import GENERATION, PER_RUN
ap = argparse.ArgumentParser(); ap.add_argument("--gate", required=True); ap.add_argument("--paired", required=True)
ap.add_argument("--packs", nargs="+", required=True); ap.add_argument("--sums", nargs="+", required=True)
ap.add_argument("--familywise", type=float, default=2.97); ap.add_argument("--shifts", type=float, nargs="+", default=[0.005, 0.01])
ap.add_argument("--result"); a = ap.parse_args(); Q = GENERATION + PER_RUN
z = lambda x: 0.5 * math.erfc(-x / math.sqrt(2)); pw = lambda s, e, c: z(s / e - c) + z(-s / e - c)
seR = {x["quantity"]: x["std_err"] for x in json.load(open(a.gate))["quantities"]}
p = json.load(open(a.paired)); seP = {q: v["std_err"] for q, v in p["quantities"].items()}; cP = p["threshold_5_percent"]
V = []
for pack, pat in zip(a.packs, a.sums, strict=True):
    for f in sorted(glob.glob(pack + "/run_*/run.json")):
        j = json.load(open(f)); k = int(f.split("/run_")[-1].split("/")[0])
        if j["rc"] != 0 or not j["events_out"]: continue
        d = pd.read_parquet(pat.replace("%k", str(k)))
        V.append([d["w_" + q].sum() / d["w"].sum() for q in GENERATION] + [j["fxfx_xs_pb_as_printed"][0] * j["events_requested"] / 17500.0, j["events_out"] / j["events_requested"]])
V = np.array(V); rel = V / V.mean(0) - 1; seU = {q: math.sqrt(2) * rel[:, i].std(ddof=1) / math.sqrt(len(V)) for i, q in enumerate(Q)}
rules = {"0007_against_release1": (seR, 2.0), "familywise_against_release1": (seR, a.familywise),
         "unpaired_same_version": (seU, a.familywise), "paired_same_job": (seP, cP)}
out = {"runs_for_unpaired": len(V), "paired_limit": cP, "familywise_limit": a.familywise,
       "quantities": {q: {r: {"std_err": round(se[q], 6), "shift_at_the_limit": round(c * se[q], 6), **{"detection_%g" % s: round(pw(s, se[q], c), 3) for s in a.shifts}} for r, (se, c) in rules.items()} for q in Q}}
print(json.dumps(out, indent=1))
if a.result: json.dump(out, open(a.result, "w"), indent=1)
