#!/usr/bin/env python3
"""Share of tracker simhits and truth particles later than a global time T, from the tables of reference chain runs.
   late_tables.py <run dir> [<run dir> ...]"""
import sys, glob, numpy as np, pyarrow.parquet as pq, pyarrow.compute as pc
T = [10, 20, 30, 50, 100, 200, 500, 1000, 5000, 10000]
U = float(__import__("os").environ.get("TIME_UNIT", "1"))
DET = {}
n_ev = 0; tot = {}; late = {}; ptot = 0; plate = np.zeros(len(T)); pl_pdg = {}
for d in sys.argv[1:]:
    t = pq.read_table(glob.glob(d + "/tracker_simhits/*.parquet")[0], columns=["true_time", "detector", "particle_id"])
    n_ev += t.num_rows
    tt = pc.list_flatten(t["true_time"]).to_numpy() / U; det = pc.list_flatten(t["detector"]).to_numpy()
    for k in list(np.unique(det)) + [-1]:
        m = slice(None) if k == -1 else det == k
        x = tt[m]
        tot[k] = tot.get(k, 0) + x.size
        late[k] = late.get(k, np.zeros(len(T))) + np.array([(x > c).sum() for c in T])
    p = pq.read_table(glob.glob(d + "/particles/*.parquet")[0], columns=["time", "pdg_id"])
    pt = pc.list_flatten(p["time"]).to_numpy() / U; pdg = pc.list_flatten(p["pdg_id"]).to_numpy()
    ptot += pt.size; plate += np.array([(pt > c).sum() for c in T])
    for c in np.unique(pdg[pt > 50]):
        pl_pdg[c] = pl_pdg.get(c, 0) + int(((pt > 50) & (pdg == c)).sum())
print("events", n_ev)
print("T ns        " + "".join("%9d" % c for c in T))
for k in sorted(tot):
    print("simhits det %3d n/ev %8.1f %% later:" % (k, tot[k] / n_ev) + "".join("%9.3f" % v for v in 100 * late[k] / tot[k]))
print("particles n/ev %8.1f %% made later:" % (ptot / n_ev) + "".join("%9.3f" % v for v in 100 * plate / ptot))
print("particles made after 50 ns by pdg:", sorted(pl_pdg.items(), key=lambda x: -x[1])[:12])
