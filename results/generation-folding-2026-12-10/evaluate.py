"""Evaluation of the folding pilot: f, types, cost, figure of merit, and effective events per bin.

    evaluate.py <result dir of the event job> [-o summary.json]        labels <arm>_n<node>

Effective events of a bin with n events and weight signs s: (sum s)^2 / n. Errors: binomial for f, propagated to the power.
"""
import glob
import gzip
import json
import math
import sys

REST = 93.8 + 13.5
res = sys.argv[1]
ARMS = ["f111", "f211", "f121", "f221"]
BINS = {"top pT [GeV]": (2, [0, 50, 100, 150, 200, 300, 400, 600, 1e9]), "HT [GeV]": (5, [0, 100, 200, 300, 500, 800, 1e9]),
        "jets": (1, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 1e9])}
out = {}
for arm in ARMS:
    J = [json.load(open(f)) for f in sorted(glob.glob(res + "/%s_n?.json" % arm))]
    if not J:
        continue
    ev, wall = sum(j["events_out"] for j in J), sum(j["wall_s"] for j in J)
    gen = 1000 * wall / ev
    cnt = {}
    for f in sorted(glob.glob(res + "/checks/%s_n?/signs.txt" % arm)):
        d = json.loads(open(f).read().strip().split("\n")[-1])
        for m, t, neg, v in d["counts"]:
            cnt[(m, t, neg)] = cnt.get((m, t, neg), 0) + v
    n = sum(cnt.values())
    negS, negH = (sum(v for k, v in cnt.items() if k[1] == t and k[2]) / n for t in "SH")
    rows = []
    for f in glob.glob(res + "/checks/%s_n?/obs_*.txt.gz" % arm):
        rows += [list(map(float, l.split())) for l in gzip.open(f, "rt") if l[0] != "#" and l.strip()]
    f = sum(r[0] < 0 for r in rows) / len(rows)
    ef = math.sqrt(f * (1 - f) / len(rows))
    p, ep = (1 - 2 * f) ** 2, 4 * (1 - 2 * f) * ef
    shapes = {}
    for name, (c, e) in BINS.items():
        b = []
        for lo, hi in zip(e, e[1:]):
            s = [1 if r[0] > 0 else -1 for r in rows if lo <= r[c] < hi]
            k = len(s)
            b.append({"lo": lo, "n": k, "share": k / len(rows), "power": (sum(s) / k) ** 2 if k else None,
                      "power_err": 2 * abs(sum(s) / k) * math.sqrt(max(0, 1 - (sum(s) / k) ** 2) / k) if k else None})
        shapes[name] = b
    out[arm] = {"events": ev, "survival": ev / sum(j["events_requested"] for j in J), "gen_ms": gen, "gen_ms_by_node": [1000 * j["wall_s"] / j["events_out"] for j in J],
                "f": f, "f_err": ef, "neg_S": negS, "neg_H": negH, "power": p, "power_err": ep, "fom": (gen + REST) / p,
                "fom_err": (gen + REST) / p * ep / p, "matched": n, "events_obs": len(rows), "shapes": shapes}
b = out["f111"]
print("arm    events  f [%]         neg S   neg H   power          gen ms (nodes)          FOM          against 111")
for a, r in out.items():
    q = r["fom"] / b["fom"]
    eq = q * math.hypot(r["fom_err"] / r["fom"], b["fom_err"] / b["fom"]) if a != "f111" else 0
    r["fom_ratio"], r["fom_ratio_err"] = q, eq
    r["break_even_gen_ms"] = b["fom"] * r["power"] - REST
    print("%s %7d  %.2f +- %.2f  %.2f%%  %.2f%%  %.4f +- %.4f  %.1f (%s)  %.0f +- %.0f  %+.1f%% +- %.1f%%  break-even %.0f" % (
        a, r["events"], 100 * r["f"], 100 * r["f_err"], 100 * r["neg_S"], 100 * r["neg_H"], r["power"], r["power_err"], r["gen_ms"],
        ", ".join("%.1f" % x for x in r["gen_ms_by_node"]), r["fom"], r["fom_err"], 100 * (q - 1), 100 * eq, r["break_even_gen_ms"]))
for name in BINS:
    print("\n" + name + ": chain cost per effective event in the bin, against 111 (power 111 in brackets)")
    for i, x in enumerate(b["shapes"][name]):
        t = []
        for a, r in out.items():
            y = r["shapes"][name][i]
            if a != "f111" and y["power"] and x["power"]:
                # events in the bin per produced event times their power
                q = (r["gen_ms"] + REST) / (b["gen_ms"] + REST) * x["share"] * x["power"] / (y["share"] * y["power"])
                t.append("%s %+.0f%% +- %.0f%%" % (a, 100 * (q - 1), 100 * q * math.hypot(y["power_err"] / y["power"], x["power_err"] / x["power"])))
        print("  from %4.0f  share %.3f (%.3f)  %s" % (x["lo"], x["share"], x["power"] or 0, "   ".join(t)))
if "-o" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("-o") + 1], "w"), indent=1)
