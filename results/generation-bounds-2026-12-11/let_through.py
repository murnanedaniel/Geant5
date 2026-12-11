"""Cross-section above the bound per channel, from the counters of the event generation and the stored grids.
    let_through.py <counters json> <SubProcesses dir with grids> [-v]
A trial takes an interval in every dimension with a probability proportional to its bound (non-virtual part), or a flat one (virtual part). Events per trial are then
the integral of min(f, bound) divided by the mean bound B, so (events per trial) * B is the cross-section that the bound lets through.
"""
import json, math, sys
d = json.load(open(sys.argv[1])); G = sys.argv[2]
rows = []
for c, r in d["channels"].items():
    M, S = [], {}
    for l in open(G + "/" + c + "/mint_grids"):
        w = l.split()
        if w[0] == "MAX": M.append([float(x) for x in w[1:]])
        elif w[0] in ("SUM", "QSM"): S[w[0]] = [float(x) for x in w[1:]]
    vb = M.pop()[0]; assert len(M) == 32, c
    B = math.prod(sum(m[k] for m in M) / len(M) for k in range(len(M[0])))
    for part, b, i in (("novi", B, 0), ("virt", vb, 4)):
        n, t = r.get(part, 0), r.get("trials_" + part, 0)
        if not n or not t: continue
        rows.append({"channel": c, "part": part, "abs": S["SUM"][i], "abs_err": S["QSM"][i], "bound": b, "events": n, "trials": t, "over": r["over_" + part], "let": n / t * b, "let_err": math.sqrt(max(0, 1 - n / t)) * math.sqrt(n) / t * b})

def show(name, R):
    A = sum(r["abs"] for r in R); L = sum(r["let"] for r in R); ea = math.sqrt(sum(r["abs_err"]**2 for r in R)); el = math.sqrt(sum(r["let_err"]**2 for r in R))
    N = sum(r["events"] for r in R)
    print("%-22s abs %9.2f +- %6.2f  let through %9.2f +- %5.2f  missing %+6.2f +- %.2f pb = %+6.2f +- %.2f%%   above %.2f%% of %d events" % (name, A, ea, L, el, A - L, math.hypot(ea, el), 100 * (A - L) / A, 100 * math.hypot(ea, el) / A, 100 * sum(r["over"] for r in R) / N, N))
nj = lambda c: len(c.split("/")[0].split("_")[-1].replace("ttx", "").replace("x", ""))
for part in ("novi", "virt"):
    R = [r for r in rows if r["part"] == part]; show(part, R)
    for k in (0, 1, 2): show("  %d partons" % k, [r for r in R if nj(r["channel"]) == k])
    if "-v" in sys.argv:
        for p in sorted({r["channel"].split("/")[0] for r in R}): show("    " + p, [r for r in R if r["channel"].split("/")[0] == p])
    q = sorted(R, key=lambda r: r["let"] - r["abs"])
    for r in q[:8]: show("   " + r["channel"], [r])
    print("   pulls of abs - let:", " ".join("%.1f" % ((r["abs"] - r["let"]) / math.hypot(r["abs_err"], r["let_err"])) for r in sorted(R, key=lambda r: -r["abs"])[:20]))
show("all", rows)
