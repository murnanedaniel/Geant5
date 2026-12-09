#!/usr/bin/env python3
"""Truth particles of the chain's particles table by retarded birth time and birth region.

  particle_birth.py <chain runs dir> <run> [<run> ...] [--json out.json]

Retarded birth time: t - |v|/c, with t and the vertex v of the particles table (time in mm/c, positions in mm).
Birth region from the vertex, with the envelope cylinders of OpenDataDetectorEnvelopes.xml (v4.0.4):
tracker rho < 1200 mm and |z| < 3200 mm; ECal rho < 1550 mm and |z| < 3500 mm otherwise; HCal rho < 3436 mm and
|z| < 5436 mm otherwise; outside beyond. The cylinders approximate the polygonal envelopes.
Each row gives the share of all particles born later than the retarded time in that region; the rule columns give
the share a retarded-time rule removes when it removes every particle born after its limit (G<W>: W everywhere;
R<W>: W in the tracker and outside, 10.5 ns in the calorimeters).
"""
import argparse, json
import numpy as np
import pyarrow.parquet as pq
import glob

C = 299.792458  # mm per ns

ap = argparse.ArgumentParser()
ap.add_argument("runs_dir")
ap.add_argument("runs", nargs="+")
ap.add_argument("--json")
a = ap.parse_args()
tr, reg = [], []
nev = 0
for r in a.runs:
    for f in sorted(glob.glob(f"{a.runs_dir}/{r}/particles/particles_*.parquet")):
        t = pq.read_table(f, columns=["event_id", "vx", "vy", "vz", "time"])
        nev += t.num_rows  # one row per event, list columns
        vx, vy, vz, tm = (np.concatenate(t.column(c).to_pylist()).astype(float) for c in ["vx", "vy", "vz", "time"])
        rho = np.hypot(vx, vy); z = np.abs(vz); rr = np.sqrt(rho**2 + vz**2)
        tr.append((tm - rr) / C)
        g = np.full(tm.size, 3)
        g[(rho < 3436) & (z < 5436)] = 2
        g[(rho < 1550) & (z < 3500)] = 1
        g[(rho < 1200) & (z < 3200)] = 0
        reg.append(g)
tr = np.concatenate(tr); reg = np.concatenate(reg); n = tr.size
names = ["tracker", "ECal", "HCal", "outside"]
edges = [10.5, 25, 50, 100, 150, 1000, 10000]
out = {"events": nev, "particles": int(n), "later_than": {}, "rules": {}}
print(f"{nev} events, {n} particles ({n / nev:.1f} per event)")
print("share (%) of all particles born later than T (retarded), by birth region")
print("T ns    " + "".join(f"{x:>10}" for x in names + ["all"]))
for e in edges:
    row = [100.0 * np.sum((tr > e) & (reg == k)) / n for k in range(4)] + [100.0 * np.sum(tr > e) / n]
    out["later_than"][str(e)] = dict(zip(names + ["all"], row))
    print(f"{e:<8}" + "".join(f"{x:10.3f}" for x in row))
for w in [25, 50, 100, 150]:
    g = 100.0 * np.sum(tr > w) / n
    calo = (reg == 1) | (reg == 2)
    rr_ = 100.0 * np.sum((calo & (tr > 10.5)) | (~calo & (tr > w))) / n
    out["rules"][f"G{w}"] = g; out["rules"][f"R{w}"] = rr_
out["rules"]["C"] = 100.0 * np.sum(((reg == 1) | (reg == 2)) & (tr > 10.5)) / n
print("removed by rule (%):", " ".join(f"{k}={v:.3f}" for k, v in out["rules"].items()))
if a.json:
    json.dump(out, open(a.json, "w"), indent=1)
