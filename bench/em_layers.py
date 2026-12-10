#!/usr/bin/env python3
"""Layer profile, cells above threshold and recalibration numbers for docs/benchmarks/em_settings.md.

  em_layers.py extract <directory with */edm4hep.root> <out.npz>         needs uproot (in the image)
  em_layers.py compare <ref.npz>[,<more>] <arm.npz>[,<more>] [--json f]  shifts in %, as they are and after one scale factor per calorimeter
  em_layers.py response <dir> <reference> <arm> [...] [--json f]         <dir>/gun_<particle>_<GeV>_<b|e>.<arm>.npz: response and resolution

Cells are the entries of the Geant4 calorimeter collections, before digitisation and without its time window. The thresholds are those of the calorimeter
digitisation in the reconstruction image: 50 keV in the ECal and 250 keV in the HCal. One-thread files hold every event twice (issue 5): the first copy is used.
"""
import argparse
import glob
import json
import math
import os
import sys

import numpy as np

CALO = ["ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap"]
THRESHOLD = [50e-6, 50e-6, 250e-6, 250e-6]  # GeV
LAYERS = 50
SCALES = np.linspace(0.96, 1.12, 33)        # cells above threshold are stored for these scale factors
GROUPS = [("layer 1", 1, 1), ("layers 2-5", 2, 5), ("layers 6-10", 6, 10), ("layers 11-20", 11, 20), ("layers 21-", 21, LAYERS - 1)]


def extract_file(path):
    import awkward as ak
    import uproot
    t = uproot.open(path)["events"]
    number = ak.to_numpy(ak.flatten(t["EventHeader/EventHeader.eventNumber"].array()))
    _, first = np.unique(number, return_index=True)
    n = len(first)
    energy, cells, above = (np.zeros((n, 4, LAYERS)) for _ in range(3))
    low = np.zeros((n, 4, 2))                            # cells and energy below twice the threshold in layer 1
    scaled_n, scaled_e = np.zeros((n, 4, len(SCALES))), np.zeros((n, 4, len(SCALES)))
    for c, name in enumerate(CALO):
        ids = t["%sCollection/%sCollection.cellID" % (name, name)].array()[first]
        es = t["%sCollection/%sCollection.energy" % (name, name)].array()[first]
        ev = np.repeat(np.arange(n), ak.to_numpy(ak.num(es)))
        e = ak.to_numpy(ak.flatten(es)).astype(float)
        layer = ((ak.to_numpy(ak.flatten(ids)) >> np.uint64(16)) & np.uint64(63)).astype(int)
        np.add.at(energy, (ev, c, layer), e)
        np.add.at(cells, (ev, c, layer), 1)
        np.add.at(above, (ev, c, layer), e > THRESHOLD[c])
        m = (layer == 1) & (e < 2 * THRESHOLD[c])
        np.add.at(low, (ev[m], c, 0), 1)
        np.add.at(low, (ev[m], c, 1), e[m])
        for i, s in enumerate(SCALES):
            m = e * s > THRESHOLD[c]
            scaled_n[:, c, i] = np.bincount(ev[m], minlength=n)
            scaled_e[:, c, i] = s * np.bincount(ev[m], weights=e[m], minlength=n)
    return number[first], energy, cells, above, low, scaled_n, scaled_e


def extract(top, out):
    from concurrent.futures import ProcessPoolExecutor
    files = sorted(glob.glob(os.path.join(top, "*", "edm4hep.root")))
    if not files:
        sys.exit("no files in " + top)
    with ProcessPoolExecutor(min(64, len(files))) as ex:
        parts = list(ex.map(extract_file, files))
    key = np.concatenate([np.array(["%s/%d" % (os.path.basename(os.path.dirname(f)), k) for k in p[0]]) for f, p in zip(files, parts)])
    arrays = [np.concatenate([p[i] for p in parts]) for i in range(1, 7)]
    np.savez_compressed(out, key=key, **dict(zip(("energy", "cells", "above", "low", "scaled_n", "scaled_e"), arrays)))


def load(spec):
    """One or several files, separated by commas, as one sample."""
    files = [np.load(f) for f in spec.split(",")]
    d = {k: np.concatenate([f[k] for f in files]) for k in files[0].files if k != "key"}
    d["key"] = np.concatenate([np.array(["%d/%s" % (i, k) for k in f["key"]]) for i, f in enumerate(files)])
    return d


def shift(a, b, da=None, db=None):
    """Shift in % of sum(b)/sum(db) against sum(a)/sum(da) with the error from the paired events."""
    n = len(a)
    if a.sum() == 0 or b.sum() == 0:
        return float("nan"), float("nan")
    ya = a / a.mean() - (da / da.mean() if da is not None else 0)
    yb = b / b.mean() - (db / db.mean() if db is not None else 0)
    r = (b.mean() / (db.mean() if db is not None else 1)) / (a.mean() / (da.mean() if da is not None else 1))
    return 100 * (r - 1), 100 * r * float(np.std(yb - ya, ddof=1)) / math.sqrt(n)


def compare(ref, arm):
    a, b = load(ref), load(arm)
    if list(a["key"]) != list(b["key"]):
        sys.exit("not the same events")
    out = {"events": len(a["key"]), "calorimeters": {}}
    print("%d events; shifts in %% (error)" % out["events"])
    f = lambda v: "%+.2f(%.2f)" % v
    for c, name in enumerate(CALO):
        ea, eb = a["energy"][:, c].sum(1), b["energy"][:, c].sum(1)
        na, nb = a["above"][:, c].sum(1), b["above"][:, c].sum(1)
        s = ea.sum() / eb.sum()
        rn = np.array([np.interp(s, SCALES, row) for row in b["scaled_n"][:, c]])
        re = np.array([np.interp(s, SCALES, row) for row in b["scaled_e"][:, c]])
        one = int(np.argmin(abs(SCALES - 1)))
        q = {"energy": shift(ea, eb), "cells": shift(a["cells"][:, c].sum(1), b["cells"][:, c].sum(1)), "cells above threshold": shift(na, nb),
             "scale factor": float(s), "cells above threshold, rescaled": shift(na, rn),
             "energy per cell above threshold, rescaled": shift(a["scaled_e"][:, c, one], re, na, rn),
             "cells in layer 1 below twice the threshold": shift(a["low"][:, c, 0], b["low"][:, c, 0]),
             "energy in those": shift(a["low"][:, c, 1], b["low"][:, c, 1])}
        for label, lo, hi in GROUPS:
            x, y = (d["energy"][:, c, lo:hi + 1].sum(1) for d in (a, b))
            q["energy " + label] = shift(x, y)
            q["share of energy " + label] = shift(x, y, ea, eb)      # unchanged by a scale factor
            q["cells above threshold " + label] = shift(a["above"][:, c, lo:hi + 1].sum(1), b["above"][:, c, lo:hi + 1].sum(1))
        out["calorimeters"][name] = q
        print("\n%s, scale factor %.4f" % (name, s))
        for k, v in q.items():
            if k != "scale factor":
                print("  %-46s %s%s" % (k, f(v), "   clearly outside 0.1% (four errors)" if out["events"] >= 256 and abs(v[0]) - 4 * v[1] > 0.1 else ""))
    return out


def spread(x):
    """Mean and relative width of the central 98% around the median, with errors."""
    lo, hi = np.quantile(x, [0.01, 0.99])
    y = x[(x >= lo) & (x <= hi)]
    m, s, n = y.mean(), y.std(ddof=1), len(y)
    k = ((y - m) ** 4).mean() / s ** 4
    return m, s / math.sqrt(n), s / m, s / m * math.sqrt(max(k - 1, 0) / (4 * n))


def response(top, ref, arms):
    """Response and width of single particles. The two calorimeters are combined with one weight, fitted on pions of the reference and kept for all arms."""
    points = sorted({os.path.basename(p).split(".")[0] for p in glob.glob(os.path.join(top, "gun_*.%s.npz" % ref))})
    data = {(p, x): np.load(os.path.join(top, "%s.%s.npz" % (p, x)))["energy"].sum(2) for p in points for x in [ref] + arms}
    out = {}
    for end, (ie, ih) in {"b": (0, 2), "e": (1, 3)}.items():
        mine = [p for p in points if p.endswith("_" + end)]
        if not mine:
            continue
        pions = [data[p, ref] for p in mine if "pi" in p]
        best = min(np.linspace(0.2, 3, 281), key=lambda w: sum(spread(d[:, ie] + w * d[:, ih])[2] for d in pions)) if pions else 1.0
        print("\n%s: weight of the HCal %.2f" % ("barrel" if end == "b" else "endcap", best))
        for p in mine:
            r = {x: spread(data[p, x][:, ie] + best * data[p, x][:, ih]) for x in [ref] + arms}
            for x in arms:
                shift_, err = 100 * (r[x][0] / r[ref][0] - 1), 100 * math.hypot(r[x][1] / r[x][0], r[ref][1] / r[ref][0])
                wide, werr = r[x][2] / r[ref][2], math.hypot(r[x][3] / r[x][2], r[ref][3] / r[ref][2]) * r[x][2] / r[ref][2]
                out["%s %s" % (p, x)] = {"events": len(data[p, x]), "response_shift": [shift_, err], "width_reference": r[ref][2], "width_ratio": [wide, werr]}
                print("  %-16s %-10s response %+.2f(%.2f) %%, width %.4f -> %.4f, ratio %.3f(%.3f), %d events" % (p, x, shift_, err, r[ref][2], r[x][2], wide, werr, len(data[p, x])))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["extract", "compare", "response"])
    ap.add_argument("args", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.mode == "extract":
        return extract(*a.args)
    out = compare(*a.args) if a.mode == "compare" else response(a.args[0], a.args[1], a.args[2:])
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
