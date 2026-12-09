#!/usr/bin/env python3
"""Late tracker simhits split by when their particle was made, from the tables of reference chain runs.
   late_hits_origin.py <run dir> ...   (TIME_UNIT=299.792458: table time is in mm/c)"""
import sys, glob, os, numpy as np, pyarrow.parquet as pq
U = float(os.environ.get("TIME_UNIT", "299.792458"))
T = [30, 50, 100, 1000, 5000]
EARLY = 20.0
n = 0; tot = 0; late = np.zeros(len(T)); late_early = np.zeros(len(T)); nopart = np.zeros(len(T))
pdg_late = {}
for d in sys.argv[1:]:
    h = pq.read_table(glob.glob(d + "/tracker_simhits/*.parquet")[0], columns=["event_id", "true_time", "particle_id"]).to_pydict()
    p = pq.read_table(glob.glob(d + "/particles/*.parquet")[0], columns=["event_id", "particle_id", "time", "pdg_id"]).to_pydict()
    pe = {e: i for i, e in enumerate(p["event_id"])}
    for i, e in enumerate(h["event_id"]):
        tt = np.asarray(h["true_time"][i]) / U; pid = np.asarray(h["particle_id"][i], dtype=np.uint64)
        j = pe[e]
        ppid = np.asarray(p["particle_id"][j], dtype=np.uint64); pt = np.asarray(p["time"][j]) / U; ppdg = np.asarray(p["pdg_id"][j])
        o = np.argsort(ppid); k = np.searchsorted(ppid[o], pid); k[k >= len(o)] = 0
        found = ppid[o][k] == pid
        made = np.where(found, pt[o][k], np.nan); pdg = np.where(found, ppdg[o][k], 0)
        n += 1; tot += tt.size
        for a, c in enumerate(T):
            m = tt > c
            late[a] += m.sum(); late_early[a] += (m & (made < EARLY)).sum(); nopart[a] += (m & ~found).sum()
        m = (tt > 100) & (made < EARLY)
        for c in np.unique(pdg[m]): pdg_late[int(c)] = pdg_late.get(int(c), 0) + int((pdg[m] == c).sum())
print("events %d, simhits per event %.1f" % (n, tot / n))
print("T ns                                    " + "".join("%9d" % c for c in T))
print("%% of simhits later than T              " + "".join("%9.3f" % v for v in 100 * late / tot))
print("  of these, particle made before %d ns " % EARLY + "".join("%9.3f" % v for v in 100 * late_early / tot))
print("  of these, particle made later         " + "".join("%9.3f" % v for v in 100 * (late - late_early - nopart) / tot))
print("  no particle in the truth record       " + "".join("%9.3f" % v for v in 100 * nopart / tot))
print("hits after 100 ns of early particles, by pdg:", sorted(pdg_late.items(), key=lambda x: -x[1])[:8])
