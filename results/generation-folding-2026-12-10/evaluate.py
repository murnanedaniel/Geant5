"""Evaluation of the folding pilot: f, types, cost, figure of merit, and effective events per bin.

    evaluate.py <checks dir of the event job> [-o summary.json] [--all-seeds]

Cost: time from the start of a pack until its last good run ended, for 16 runs. Where one of the 16 runs failed, its events are added at the mean
of the others, because it held its cores for most of the time. The two seeds that failed in at least one setting are left out of every
setting, unless --all-seeds is given. Effective events of a bin with n events and signs s: (sum s)^2 / n.
Costs: as measured with the grids of the pilot, and the 23.5 node-ms of the production grids times the ratio of the pack times or (used on the page) of the CPU times.
"""
import glob
import gzip
import json
import math
import os
import sys

REST, OFFICIAL = 93.8 + 13.5, 23.5
OUT = {91000015, 92000012}
res, allseeds = sys.argv[1], "--all-seeds" in sys.argv
here = os.path.dirname(os.path.abspath(__file__))
BINS = {"top pT [GeV]": (2, [0, 50, 100, 150, 200, 300, 400, 1e9]), "HT [GeV]": (5, [0, 100, 200, 300, 500, 800, 1e9]), "jets": (1, [0, 1, 2, 3, 4, 5, 6, 1e9])}
out = {}
for arm in ("f111", "f211", "f121", "f221"):
    rows, gen, cpu, ev, req, cnt = [], [], 0, 0, 0, {}
    for k in "01":
        runs = json.load(open("%s/runs/%s_n%s.json" % (here, arm, k)))
        good = [r for r in runs if r["rc"] == 0]
        n = sum(r["events_out"] for r in good)
        gen.append(1000 * max(r["end_s"] for r in good) / (n * 16 / len(good)))
        for r in good:
            if r["seed"] in OUT and not allseeds:
                continue
            cpu, ev, req = cpu + r["cpu_s"], ev + r["events_out"], req + r["events_requested"]
            x = [list(map(float, l.split())) for l in gzip.open("%s/%s_n%s/obs_%d.txt.gz" % (res, arm, k, r["run"]), "rt") if l[0] != "#" and l.strip()]
            assert len(x) == r["events_out"]
            rows += x
        for m, t, neg, v in json.loads(open("%s/%s_n%s/signs.txt" % (res, arm, k)).read().strip().split("\n")[-1])["counts"]:
            cnt[(m, t, neg)] = cnt.get((m, t, neg), 0) + v
    N = sum(cnt.values())
    f = sum(r[0] < 0 for r in rows) / len(rows)
    ef = math.sqrt(f * (1 - f) / len(rows))
    shapes = {}
    for name, (c, e) in BINS.items():
        shapes[name] = []
        for lo, hi in zip(e, e[1:]):
            s = [1 if r[0] > 0 else -1 for r in rows if lo <= r[c] < hi]
            m = sum(s) / len(s)
            shapes[name].append({"from": lo, "events": len(s), "share": len(s) / len(rows), "power": m * m, "power_err": 2 * abs(m) * math.sqrt((1 - m * m) / len(s))})
    out[arm] = {"events": ev, "survival": ev / req, "f": f, "f_err": ef, "neg_S": sum(v for k, v in cnt.items() if k[1] == "S" and k[2]) / N,
                "neg_H": sum(v for k, v in cnt.items() if k[1] == "H" and k[2]) / N, "power": (1 - 2 * f) ** 2, "power_err": 4 * (1 - 2 * f) * ef,
                "gen_ms_by_node": gen, "gen_ms": sum(gen) / 2, "cpu_ms": 1000 * cpu / ev, "shapes": shapes}
b = out["f111"]
for a, r in out.items():
    r["gen_ratio"], r["cpu_ratio"] = r["gen_ms"] / b["gen_ms"], r["cpu_ms"] / b["cpu_ms"]
    for tag, g, g0 in (("pilot", r["gen_ms"], b["gen_ms"]), ("scaled", OFFICIAL * r["gen_ratio"], OFFICIAL), ("scaled_cpu", OFFICIAL * r["cpu_ratio"], OFFICIAL)):
        q = (g + REST) / (g0 + REST) * b["power"] / r["power"]
        r["fom_" + tag] = {"gen_ms": g, "fom": (g + REST) / r["power"], "ratio": q, "ratio_err": q * math.hypot(r["power_err"] / r["power"], b["power_err"] / b["power"]) if a != "f111" else 0}
    print("%s %6d events  f %.2f +- %.2f%%  neg S %.2f%%  neg H %.2f%%  power %.4f +- %.4f  survival %.4f" % (a, r["events"], 100 * r["f"], 100 * r["f_err"], 100 * r["neg_S"], 100 * r["neg_H"], r["power"], r["power_err"], r["survival"]))
    print("     generation %.1f node-ms (%.1f, %.1f), ratio %.2f; CPU %.0f ms per event, ratio %.2f" % (r["gen_ms"], r["gen_ms_by_node"][0], r["gen_ms_by_node"][1], r["gen_ratio"], r["cpu_ms"], r["cpu_ratio"]))
    for tag in ("pilot", "scaled", "scaled_cpu"):
        x = r["fom_" + tag]
        print("     %-10s generation %.1f  figure of merit %.0f  against 111 %+.1f%% +- %.1f%%" % (tag, x["gen_ms"], x["fom"], 100 * (x["ratio"] - 1), 100 * x["ratio_err"]))
for name in BINS:
    print("\n" + name + ": chain cost per effective event in the bin against 111, production cost scaled with the CPU ratio (in brackets: power of 111)")
    for i, x in enumerate(b["shapes"][name]):
        t = []
        for a in ("f211", "f121", "f221"):
            y = out[a]["shapes"][name][i]
            q = (OFFICIAL * out[a]["cpu_ratio"] + REST) / (OFFICIAL + REST) * x["share"] * x["power"] / (y["share"] * y["power"])
            t.append("%s %+.0f%% +- %.0f%%" % (a, 100 * (q - 1), 100 * q * math.hypot(y["power_err"] / y["power"], x["power_err"] / x["power"])))
        print("  from %4.0f  share %.3f (%.3f)  %s" % (x["from"], x["share"], x["power"], "   ".join(t)))
if "-o" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("-o") + 1], "w"), indent=1)
