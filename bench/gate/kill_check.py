#!/usr/bin/env python3
"""Check of the shadow marking against a real kill (docs/benchmarks/invisible_subtrees.md).

    kill_check.py extract <pool dir with w*/edm4hep.root> <out.json>      in the image (uproot)
    kill_check.py compare <official.json> <kill.json> <shadow dir with shadow_*.jsonl> <rank> [--json out]

extract: per event (worker, event number), the energy and number of cells of each calorimeter, the hits of each other hit collection,
and the particles of MCParticles (all, and those with generator status 0, made by the simulation).
compare: the observed loss, official minus kill summed over the events with its standard error from the event differences, against
the loss that the shadow marking predicts at that rank. A kill changes the random numbers that follow, so the rest of each event is a
new sample: the observed loss is the marked one plus noise of mean zero.
"""
import glob
import json
import sys

import numpy as np

CALO = ["ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"]


def extract(pool, out):
    import awkward as ak
    import uproot
    rows = {}
    for path in sorted(glob.glob(f"{pool}/w*/edm4hep.root")):
        w = path.split("/")[-2]
        t = uproot.open(path)["events"]
        number = ak.to_numpy(ak.flatten(t["EventHeader/EventHeader.eventNumber"].array()))
        _, first = np.unique(number, return_index=True)
        names = sorted({k.split("/")[0] for k in t.keys() if "/" in k and k.split("/")[0] + "." in k.split("/")[-1]})
        cols = {}
        for c in CALO:
            e = t[f"{c}/{c}.energy"].array()[first]
            cols[c + " energy"] = ak.to_numpy(ak.sum(e, axis=1))
            cols[c + " cells"] = ak.to_numpy(ak.num(e))
        hits = [n for n in names if n not in CALO and n.endswith(("Readout", "Hits"))]
        for n in hits:
            cols[n] = ak.to_numpy(ak.num(t[f"{n}/{n}.cellID"].array()[first]))
        status = t["MCParticles/MCParticles.generatorStatus"].array()[first]
        cols["MCParticles"] = ak.to_numpy(ak.num(status))
        cols["MCParticles simulated"] = ak.to_numpy(ak.sum(status == 0, axis=1))
        for i, ev in enumerate(number[first]):
            rows[f"{w}:{int(ev)}"] = {k: float(v[i]) for k, v in cols.items()}
    json.dump(rows, open(out, "w"))
    print(f"{pool}: {len(rows)} events")


def compare(off, kill, shadow, rank, out=None):
    a, b = json.load(open(off)), json.load(open(kill))
    keys = sorted(set(a) & set(b))
    if len(keys) != len(a) or len(keys) != len(b):
        sys.exit(f"events differ: {len(a)} official, {len(b)} kill, {len(keys)} in both")
    rows = []
    for f in sorted(glob.glob(f"{shadow}/shadow_*.jsonl")):
        rows += [json.loads(line) for line in open(f)]
    if len(rows) != len(keys):
        sys.exit(f"{len(rows)} marked events, {len(keys)} in the pools")
    marked = np.zeros(11)
    for r in rows:
        for k, v in r["by_rank"].items():
            if int(k) <= rank:
                marked += np.array(v)
    pred = {CALO[c] + " energy": marked[c] for c in range(4)}
    pred.update({CALO[c] + " cells": marked[4 + c] for c in range(4)})
    pred["MCParticles simulated"] = marked[9]
    pred["tracker hits"] = marked[8]
    hitcols = [k for k in a[keys[0]] if k.endswith(("Readout", "Hits"))]
    result, bad = {"events": len(keys), "rank": rank, "quantities": {}}, 0
    for q in list(pred):
        if q == "tracker hits":
            d = np.array([sum(a[k][h] for h in hitcols) - sum(b[k][h] for h in hitcols) for k in keys])
            tot = sum(sum(a[k][h] for h in hitcols) for k in keys)
        else:
            d = np.array([a[k][q] - b[k][q] for k in keys])
            tot = sum(a[k][q] for k in keys)
        obs, se = d.sum(), d.std(ddof=1) * np.sqrt(len(d))
        pull = (obs - pred[q]) / se if np.isfinite(se) and se > 0 else float("nan")
        ok = bool(np.isfinite(pull) and abs(pull) <= 2)       # no error, no agreement
        bad += not ok
        result["quantities"][q] = {"total": tot, "marked": pred[q], "observed": obs, "se": se, "pull": pull, "ok": bool(ok)}
        print(f"{q:28} total {tot:.6g}; marked loss {pred[q]:.6g} ({pred[q] / tot:.3%}); observed {obs:.6g} ± {se:.3g} "
              f"({obs / tot:.3%}); pull {pull:+.2f} {'ok' if ok else 'DIFFERS'}")
    result["all_ok"] = bad == 0
    print("marking agrees with the real kill" if bad == 0 else f"{bad} quantities differ by more than 2 standard errors")
    if out:
        json.dump(result, open(out, "w"), indent=1)
    return bad


if __name__ == "__main__":
    if sys.argv[1] == "extract":
        extract(sys.argv[2], sys.argv[3])
    else:
        out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
        sys.exit(1 if compare(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), out) else 0)
