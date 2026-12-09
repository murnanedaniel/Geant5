#!/usr/bin/env python3
"""Per-event summary of a generator file for the physics gate (docs/benchmarks/physics_gate.md).

    gen_event_summary.py <events.hepmc or .hepmc.gz> --run <id> -o summary.parquet

Reads HepMC3 or HepMC2 text. The momentum unit is taken from the U record (GEV or MEV) and momenta are converted
to GeV before any cut. Every event must have its own U record ahead of its particles, or the tool stops. For every event: the first weight w, and w times each of
  stable           number of final-state particles (status 1)
  central          those with pT > 1 GeV and |eta| < 2.5
  central_sumpt    their summed pT in GeV
  pt_<lo>_<hi>     central particles by pT
  eta_<lo>_<hi>    final-state particles with pT > 1 GeV by |eta|
The events of MadGraph5_aMC@NLO carry signed weights, so a mean is sum(w x) / sum(w): a ratio of two sums,
which bench/gate/physics_gate.py handles with --weighted.
"""
import argparse
import gzip
import math
import os

import numpy as np
import pandas as pd

UNITS = {"GEV": 1.0, "MEV": 1e-3}
PT = [1, 2, 5, 10, 20, 50, 1e9]
ETA = [0, 0.5, 1.0, 1.5, 2.5, 4.0, 1e9]


def names():
    n = ["stable", "central", "central_sumpt"]
    n += ["pt_%g_%s" % (PT[i], "inf" if PT[i + 1] > 1e8 else "%g" % PT[i + 1]) for i in range(len(PT) - 1)]
    n += ["eta_%g_%s" % (ETA[i], "inf" if ETA[i + 1] > 1e8 else "%g" % ETA[i + 1]) for i in range(len(ETA) - 1)]
    return n


def events(path):
    op = gzip.open if path.endswith(".gz") else open
    w = None
    acc = None
    npt, neta = len(PT) - 1, len(ETA) - 1
    v2 = False
    unit = None   # factor to GeV, from the U record
    with op(path, "rt") as f:
        for line in f:
            c = line[0]
            if c == "P":
                if unit is None:
                    raise SystemExit("%s: an event has a particle before its U record: the momentum unit is not known" % path)
                p = line.split()
                # HepMC3: P id vertex pdg px py pz e m status. HepMC2: P barcode pdg px py pz e m status ...
                o = 3 if v2 else 4
                if p[o + 5] != "1":
                    continue
                px, py, pz = unit * float(p[o]), unit * float(p[o + 1]), unit * float(p[o + 2])
                pt = math.hypot(px, py)
                acc[0] += 1
                if pt <= 1.0:
                    continue
                aeta = abs(math.asinh(pz / pt))
                for i in range(neta):
                    if aeta < ETA[i + 1]:
                        acc[3 + npt + i] += 1
                        break
                if aeta < 2.5:
                    acc[1] += 1
                    acc[2] += pt
                    for i in range(npt):
                        if pt < PT[i + 1]:
                            acc[3 + i] += 1
                            break
            elif c == "E" and line[1] == " ":
                if acc is not None:
                    yield w, acc
                acc = [0.0] * (3 + npt + neta)
                w = None
                unit = None   # every event states its own unit
                if v2:
                    # E number mpi scale aqcd aqed process vertex vertices beam1 beam2 nrandom [randoms] nweights weights
                    e = line.split()
                    k = 12 + int(e[11])
                    w = float(e[k + 1]) if int(e[k]) > 0 else 1.0
            elif c == "W" and acc is not None and w is None:
                w = float(line.split()[1])
            elif c == "U" and line[1] == " ":
                u = line.split()[1].upper()
                if u not in UNITS:
                    raise SystemExit("%s: momentum unit %r is not GEV or MEV" % (path, u))
                unit = UNITS[u]
            elif c == "H" and "IO_GenEvent" in line:
                v2 = True
    if acc is not None:
        yield w, acc


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    ws, rows = [], []
    for w, acc in events(a.path):
        ws.append(1.0 if w is None else w)
        rows.append(acc)
    ws = np.array(ws)
    x = np.array(rows)
    d = {"run": a.run, "event": np.arange(len(ws)), "w": ws}
    for i, n in enumerate(names()):
        d["w_" + n] = ws * x[:, i]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    pd.DataFrame(d).to_parquet(a.out, index=False)
    print("%s: %d events, sum of weights %.6g, %d negative" % (a.out, len(ws), ws.sum(), (ws < 0).sum()))


if __name__ == "__main__":
    main()
