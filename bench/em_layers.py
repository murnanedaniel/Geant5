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


def chunks(path, size=160):
    """Event ranges of a file. A one-thread file holds every event twice and is read in one piece."""
    import awkward as ak
    import uproot
    number = ak.to_numpy(ak.flatten(uproot.open(path)["events"]["EventHeader/EventHeader.eventNumber"].array()))
    n = len(number)
    if len(np.unique(number)) < n:
        return [(path, 0, n)]
    return [(path, i, min(i + size, n)) for i in range(0, n, size)]


def extract_part(part):
    import awkward as ak
    import uproot
    path, start, stop = part
    t = uproot.open(path)["events"]
    read = lambda branch: t[branch].array(entry_start=start, entry_stop=stop)
    number = ak.to_numpy(ak.flatten(read("EventHeader/EventHeader.eventNumber")))
    _, first, copies = np.unique(number, return_index=True, return_counts=True)
    n = len(first)
    last = len(number) - 1 - np.unique(number[::-1], return_index=True)[1]
    energy, cells, above, above_e = (np.zeros((n, 4, LAYERS)) for _ in range(4))
    low = np.zeros((n, 4, 2))                            # cells and energy below twice the threshold in layer 1
    below = np.zeros((n, 4, 2))                          # cells and energy at or below the threshold
    scaled_n, scaled_e = np.zeros((n, 4, len(SCALES))), np.zeros((n, 4, len(SCALES)))
    for c, name in enumerate(CALO):
        all_ids, all_es = (read("%sCollection/%sCollection.%s" % (name, name, v)) for v in ("cellID", "energy"))
        ids, es = all_ids[first], all_es[first]
        if copies.max() > 1 and not (ak.all(ids == all_ids[last]) and ak.all(es == all_es[last])):
            sys.exit("%s: the copies of an event differ" % path)
        ev = np.repeat(np.arange(n), ak.to_numpy(ak.num(es)))
        e = ak.to_numpy(ak.flatten(es)).astype(float)
        layer = ((ak.to_numpy(ak.flatten(ids)) >> np.uint64(16)) & np.uint64(63)).astype(int)
        if len(layer) and layer.max() >= LAYERS:
            sys.exit("%s: layer %d" % (path, layer.max()))
        by_layer = lambda w: np.bincount(ev * LAYERS + layer, weights=w, minlength=n * LAYERS).reshape(n, LAYERS)
        over = e > THRESHOLD[c]
        energy[:, c], cells[:, c], above[:, c], above_e[:, c] = by_layer(e), by_layer(None), by_layer(over * 1.0), by_layer(over * e)
        m = (layer == 1) & (e < 2 * THRESHOLD[c])
        low[:, c, 0], low[:, c, 1] = np.bincount(ev[m], minlength=n), np.bincount(ev[m], weights=e[m], minlength=n)
        below[:, c, 0], below[:, c, 1] = np.bincount(ev[~over], minlength=n), np.bincount(ev[~over], weights=e[~over], minlength=n)
        for i, s in enumerate(SCALES):
            m = e * s > THRESHOLD[c]
            scaled_n[:, c, i] = np.bincount(ev[m], minlength=n)
            scaled_e[:, c, i] = s * np.bincount(ev[m], weights=e[m], minlength=n)
    return number[first], energy, cells, above, above_e, low, below, scaled_n, scaled_e


NAMES = ("energy", "cells", "above", "above_e", "low", "below", "scaled_n", "scaled_e")


def extract(top, out):
    """top: a directory with */edm4hep.root, or one file. Events are sorted by file and event number."""
    from concurrent.futures import ProcessPoolExecutor
    files = [top] if os.path.isfile(top) else sorted(glob.glob(os.path.join(top, "*", "edm4hep.root")))
    if not files:
        sys.exit("no files in " + top)
    with ProcessPoolExecutor(min(int(os.environ.get("G5_EXTRACT_PROCS", 64)), 64)) as ex:
        todo = [c for f in ex.map(chunks, files) for c in f]
        parts = list(ex.map(extract_part, todo))
    where = np.concatenate([np.full(len(p[0]), files.index(c[0])) for c, p in zip(todo, parts)])
    number = np.concatenate([p[0] for p in parts])
    order = np.lexsort((number, where))
    if len(np.unique(np.stack([where, number]), axis=1)[0]) != len(number):
        sys.exit("an event number comes twice")
    key = np.array(["%s/%d" % (os.path.basename(os.path.dirname(files[w])) if len(files) > 1 else "file", k) for w, k in zip(where[order], number[order])])
    np.savez_compressed(out, key=key, **{k: np.concatenate([p[i + 1] for p in parts])[order].astype(np.float32 if "_e" not in k and k not in ("energy", "low", "below") else float)
                                         for i, k in enumerate(NAMES)})


def load(spec):
    """One or several files, separated by commas, as one sample."""
    files = [np.load(f) for f in spec.split(",")]
    d = {k: np.concatenate([f[k] for f in files]) for k in files[0].files if k != "key"}
    d["key"] = np.concatenate([np.array(["%s/%s" % (os.path.basename(os.path.dirname(os.path.abspath(p))), k) for k in f["key"]]) for p, f in zip(spec.split(","), files)])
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


def resampled(statistic, n, times=400):
    """Standard deviation of a statistic over samples of the paired events drawn with replacement."""
    rng = np.random.default_rng(1)
    return np.std([statistic(rng.integers(0, n, n)) for _ in range(times)], axis=0, ddof=1)


def rescaled(a, b, c):
    """Shifts after the calorimeter of b has the energy of a: cells above threshold, and energy per such cell. The errors include the factor."""
    ea, eb, one = a["energy"][:, c].sum(1), b["energy"][:, c].sum(1), int(np.argmin(abs(SCALES - 1)))
    if not SCALES[0] < ea.sum() / eb.sum() < SCALES[-1]:
        return (float("nan"),) * 2, (float("nan"),) * 2

    def numbers(i):
        s = ea[i].sum() / eb[i].sum()
        n, e = (np.interp(s, SCALES, b[k][i, c].sum(0)) for k in ("scaled_n", "scaled_e"))
        n0, e0 = (a[k][i, c, one].sum() for k in ("scaled_n", "scaled_e"))
        return np.array([100 * (n / n0 - 1), 100 * (e / n / (e0 / n0) - 1)])
    value, error = numbers(slice(None)), resampled(numbers, len(ea))
    return (value[0], error[0]), (value[1], error[1])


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
        cells, per_cell = rescaled(a, b, c)
        below = [d["cells"][:, c].sum(1) - d["above"][:, c].sum(1) for d in (a, b)]
        one = int(np.argmin(abs(SCALES - 1)))
        q = {"energy": shift(ea, eb), "cells": shift(a["cells"][:, c].sum(1), b["cells"][:, c].sum(1)), "cells above threshold": shift(na, nb),
             "scale factor": float(s), "cells above threshold, rescaled": cells,
             "energy per cell above threshold, rescaled": per_cell,
             "energy above threshold": shift(a["scaled_e"][:, c, one], b["scaled_e"][:, c, one]), "cells below threshold": shift(*below),
             "cells in layer 1 below twice the threshold": shift(a["low"][:, c, 0], b["low"][:, c, 0]),
             "energy in those": shift(a["low"][:, c, 1], b["low"][:, c, 1])}
        for label, lo, hi in GROUPS:
            x, y = (d["energy"][:, c, lo:hi + 1].sum(1) for d in (a, b))
            q["energy " + label] = shift(x, y)
            q["share of energy " + label] = shift(x, y, ea, eb)      # unchanged by a scale factor
            q["cells above threshold " + label] = shift(a["above"][:, c, lo:hi + 1].sum(1), b["above"][:, c, lo:hi + 1].sum(1))
            if "above_e" in a and "above_e" in b:
                q["energy above threshold " + label] = shift(a["above_e"][:, c, lo:hi + 1].sum(1), b["above_e"][:, c, lo:hi + 1].sum(1))
        if "below" in a and "below" in b:
            q["energy of the cells below threshold"] = shift(a["below"][:, c, 1], b["below"][:, c, 1])
        # The committed list. Cells and energy split at the threshold were added after the data were seen: printed, not in the stop rule.
        tested = [k for k in q if "share" not in k and "rescaled" not in k and k not in ("scale factor", "cells below threshold", "energy above threshold", "energy of the cells below threshold")]
        q["failed"] = [k for k in tested if out["events"] >= 256 and abs(q[k][0]) - 4 * q[k][1] > 0.1]
        q["energy below threshold, % of the reference"] = float(100 * (1 - a["scaled_e"][:, c, one].sum() / ea.sum()))
        out["calorimeters"][name] = q
        print("\n%s, scale factor %.4f" % (name, s))
        print("  energy below threshold in the reference: %.2f%%" % q["energy below threshold, % of the reference"])
        for k, v in q.items():
            if isinstance(v, tuple):
                print("  %-46s %s%s" % (k, f(v), "   clearly outside 0.1% (four errors)" if k in q["failed"] else ""))
    return out


def spread(x):
    """Mean and relative width of the central 98% of the events. Changes in the outer 2% are not seen."""
    lo, hi = np.quantile(x, [0.01, 0.99])
    y = x[(x >= lo) & (x <= hi)]
    return y.mean(), y.std(ddof=1) / y.mean()


def response(top, ref, arms):
    """Response and width of single particles. The two calorimeters are combined with one weight, fitted on pions of the reference and kept for all arms.
    Errors from samples of the paired events with replacement, the cut on the central 98% repeated each time. The weight is fixed."""
    points = sorted({os.path.basename(p).split(".")[0] for p in glob.glob(os.path.join(top, "gun_*.%s.npz" % ref))})
    files = {(p, x): np.load(os.path.join(top, "%s.%s.npz" % (p, x))) for p in points for x in [ref] + arms}
    for (p, x), f in files.items():
        if list(f["key"]) != list(files[p, ref]["key"]):
            sys.exit("%s %s: not the same events as the reference" % (p, x))
    data = {k: f["energy"].sum(2) for k, f in files.items()}
    out = {}
    for end, (ie, ih) in {"b": (0, 2), "e": (1, 3)}.items():
        mine = [p for p in points if p.endswith("_" + end)]
        pions = [data[p, ref] for p in mine if "pi" in p]
        if not mine:
            continue
        best = min(np.linspace(0.2, 3, 281), key=lambda w: sum(spread(d[:, ie] + w * d[:, ih])[1] for d in pions)) if pions else 1.0
        print("\n%s: weight of the HCal %.2f" % ("barrel" if end == "b" else "endcap", best))
        for p in mine:
            x0 = data[p, ref][:, ie] + best * data[p, ref][:, ih]
            for x in arms:
                x1 = data[p, x][:, ie] + best * data[p, x][:, ih]

                def numbers(i):
                    (m0, w0), (m1, w1) = spread(x0[i]), spread(x1[i])
                    return np.array([100 * (m1 / m0 - 1), w1 / w0])
                v, e = numbers(slice(None)), resampled(numbers, len(x0))
                out["%s %s" % (p, x)] = {"events": len(x0), "response_shift": [v[0], e[0]], "width_reference": spread(x0)[1], "width_ratio": [v[1], e[1]],
                                         "correlation": float(np.corrcoef(x0, x1)[0, 1])}
                print("  %-12s %-10s response %+.2f(%.2f) %%, width %.4f, ratio %.3f(%.3f), correlation of the pairs %+.2f, %d events"
                      % (p, x, v[0], e[0], spread(x0)[1], v[1], e[1], out["%s %s" % (p, x)]["correlation"], len(x0)))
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
        json.dump(out, open(a.json, "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
