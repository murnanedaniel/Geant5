"""Excess above the bound and normalisation of each part, from the logs of the event generation and of the second grid step.
    excess_from_logs.py <counters json> <SubProcesses dir> [-o out.json]
let through: events per trial times the mean bound (the formula is on the page). by points: iterations of the grid step weighted by their number of points .
stored: the value the event generation uses to share out the events.
"""
import json, math, re, sys
d = json.load(open(sys.argv[1]))["channels"]; G = sys.argv[2]
rows = []
for c in open(G + "/channel_list.txt").read().split():
    M, S = [], {}
    for l in open(G + "/" + c + "/mint_grids"):
        w = l.split()
        if w[0] == "MAX": M.append([float(x) for x in w[1:]])
        elif w[0] == "SUM": S = [float(x) for x in w[1:]]
    vb = M.pop()[0]; B = math.prod(sum(m[k] for m in M) / len(M) for k in range(len(M[0])))
    n, it = 0, []
    for l in open(G + "/" + c + "/log_MINT1.txt", errors="replace"):
        if m := re.match(r"\s*Update # PS points:\s+\d+\s+-->\s+(\d+)", l): it.append((int(m.group(1)), {}))
        elif (m := re.match(r"(ABS integral|ABS virtual)\s+=\s+(\S+)\s+\+/-\s+(\S+)", l)) and it: it[-1][1][m.group(1)] = (float(m.group(2)), float(m.group(3)))
    it = [i for i in it if "ABS integral" in i[1]]; N = sum(a for a, _ in it); r = d.get(c, {})
    for part, b, i, q in (("novi", B, 0, "ABS integral"), ("virt", vb, 4, "ABS virtual")):
        v = sum(a * x[q][0] for a, x in it if q in x) / N; e = math.sqrt(sum((a * x[q][1]) ** 2 for a, x in it if q in x)) / N
        n, t = r.get(part, 0), r.get("trials_" + part, 0)
        rows.append({"channel": c, "part": part, "stored": S[i], "points": v, "points_err": e, "events": n, "trials": t, "over": r.get("over_" + part, 0), "let": n / t * b if n and t else None, "let_err": math.sqrt(n * max(0, 1 - n / t)) / t * b if n and t else None})
def show(name, R):
    U = [r for r in R if r["let"] is not None]   # channels without an event are left out of the comparison with the bound
    P, eP, L, eL = sum(r["points"] for r in U), math.sqrt(sum(r["points_err"] ** 2 for r in U)), sum(r["let"] for r in U), math.sqrt(sum(r["let_err"] ** 2 for r in U))
    s, p, ep = sum(r["stored"] for r in R), sum(r["points"] for r in R), math.sqrt(sum(r["points_err"] ** 2 for r in R))
    print("%-20s stored %8.1f  by points %8.1f +- %5.1f (%+6.2f +- %.2f%%) | let through %8.1f +- %5.1f  excess %6.1f +- %4.1f pb = %5.2f +- %.2f%% | above %5.2f%% of %d" % (name, s, p, ep, 100 * (s / p - 1), 100 * ep / p, L, eL, P - L, math.hypot(eP, eL), 100 * (P - L) / P, 100 * math.hypot(eP, eL) / P, 100 * sum(r["over"] for r in U) / max(1, sum(r["events"] for r in U)), sum(r["events"] for r in U)))
nj = lambda c: len(c.split("/")[0].split("_")[-1].replace("ttx", "").replace("x", ""))
for part in ("novi", "virt"):
    R = [r for r in rows if r["part"] == part]; show(part, R)
    for k in (0, 1, 2): show("  %d partons" % k, [r for r in R if nj(r["channel"]) == k])
    for p in sorted({r["channel"].split("/")[0] for r in R}): show("  " + p, [r for r in R if r["channel"].split("/")[0] == p])
show("all", rows)
Q = sorted((r for r in rows if r["part"] == "novi" and r["let"]), key=lambda r: -(r["points"] - r["let"]))
tot = sum(r["points"] - r["let"] for r in Q); acc = 0
for i, r in enumerate(Q):
    acc += r["points"] - r["let"]
    if i in (9, 19, 49): print("the %d channels with the largest excess hold %.0f of %.0f pb" % (i + 1, acc, tot))
if "-o" in sys.argv: json.dump(rows, open(sys.argv[sys.argv.index("-o") + 1], "w"))
