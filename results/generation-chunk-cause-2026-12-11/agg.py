import json, collections, sys
import os
J = [json.loads(l) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.jsonl"))]
five = {"GF62.0", "GF63.0", "GF79.0", "GF80.0", "GF81.0"}
A = collections.defaultdict(lambda: collections.Counter())
for j in J:
    ch = j["job"].split("/")[1].split("_")[0]
    if ch not in five: continue
    a = A[(j["pack"], ch)]
    a["jobs"] += 1
    for k in ("calls", "ev_novi", "ev_virt", "vetoed", "failed_cuts", "ml_points", "ml_qp", "ml_unstable", "ml_init", "t_total", "t_reals", "t_virt", "t_nbody", "wall", "ubf_novi", "ubf_virt"):
        a[k] += j[k] or 0
print("%-16s %-7s %5s %7s %9s %8s %7s %5s %9s %8s %8s %9s %9s" % ("pack", "chan", "jobs", "events", "calls/ev", "ml/ev", "qp", "init", "cpu/ev", "real/call", "virt/ml", "cpu/call ms", "wall/cpu"))
for (p, ch), a in sorted(A.items(), key=lambda x: (x[0][1], x[0][0])):
    ev = a["ev_novi"] + a["ev_virt"]
    print("%-16s %-7s %5d %7d %9.1f %8.3f %7d %5d %9.2f %8.4f %8.3f %9.3f %9.3f" % (p, ch, a["jobs"], ev, a["calls"] / ev, a["ml_points"] / ev, a["ml_qp"], a["ml_init"],
          a["t_total"] / ev, a["t_reals"] / a["calls"], a["t_virt"] / max(a["ml_points"], 1), 1e3 * a["t_total"] / a["calls"], a["wall"] / a["t_total"]))
