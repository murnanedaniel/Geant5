#!/usr/bin/env python3
"""Are two Geant4 output files the same inside the readout window? Run inside the image, on outputs of readout_window.

  same_window.py <a.root> <b.root> [--json out.json]

Events are paired on the event number (the first entry of a number counts: one-thread ddsim writes every event
twice). Compared as multisets, on the stored values bit by bit: truth particles (PDG code, birth time, vertex,
momentum, generator status, first parent), tracker and muon hits (cell, energy, time, position, particle),
calorimeter contributions (cell, energy, time, particle) and cells (cell, energy). End points are compared apart:
a time limit changes them by construction. Exit code 0 only if all but the end points agree in every event.
"""
import argparse
import json
import sys
from collections import Counter

import numpy as np
import uproot


def load(path):
    t = uproot.open(path)["events"]
    num = [int(x[0]) for x in t["EventHeader/EventHeader.eventNumber"].array(library="np")]
    first = {}
    for i, e in enumerate(num):
        first.setdefault(e, i)
    return t, first


def get(t, branch, i):
    return np.asarray(t[branch].array(library="np", entry_start=i, entry_stop=i + 1)[0])


def rows(*cols):
    return list(zip(*[np.asarray(c).tolist() for c in cols]))


def event(t, i):
    out = {}
    m = "MCParticles/MCParticles."
    v = [get(t, m + x, i) for x in ("PDG", "time", "vertex.x", "vertex.y", "vertex.z", "momentum.x", "momentum.y", "momentum.z", "generatorStatus")]
    key = rows(*v)
    b, e = get(t, m + "parents_begin", i), get(t, m + "parents_end", i)
    par = get(t, "_MCParticles_parents/_MCParticles_parents.index", i)
    out["particles"] = Counter((k, key[par[x]] if y > x else None) for k, x, y in zip(key, b, e))
    end = rows(*[get(t, m + x, i) for x in ("endpoint.x", "endpoint.y", "endpoint.z")])
    out["end points"] = Counter(zip(key, end))
    names = sorted({k.split("/")[0] for k in t.keys()})
    for c in names:
        if c.startswith("_") or c == "MCParticles":
            continue
        p = f"{c}/{c}."
        if p + "eDep" in t:
            own = get(t, f"_{c}_particle/_{c}_particle.index", i)
            h = rows(*[get(t, p + x, i) for x in ("cellID", "eDep", "time", "position.x", "position.y", "position.z")])
            out[c] = Counter((x, key[o]) for x, o in zip(h, own))
        elif p + "contributions_begin" in t:
            q = f"{c}Contributions/{c}Contributions."
            cell, en = get(t, p + "cellID", i), get(t, p + "energy", i)
            b, e = get(t, p + "contributions_begin", i), get(t, p + "contributions_end", i)
            idx = get(t, f"_{c}_contributions/_{c}_contributions.index", i)
            own = get(t, f"_{c}Contributions_particle/_{c}Contributions_particle.index", i)
            ce, ct = get(t, q + "energy", i).tolist(), get(t, q + "time", i).tolist()
            cc = Counter()
            for cid, x, y in zip(cell.tolist(), b, e):
                for j in idx[x:y]:
                    cc[(cid, ce[j], ct[j], key[own[j]])] += 1
            out[c + " contributions"] = cc
            out[c + " cells"] = Counter(rows(cell, en))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--json")
    ap.add_argument("--show", type=int, default=0, help="print this many differing items per collection")
    ap.add_argument("--events", type=int, default=0, help="compare only the first N event numbers (default: all)")
    a = ap.parse_args()
    (ta, fa), (tb, fb) = load(a.a), load(a.b)
    if set(fa) != set(fb) or not fa:
        print(f"different events: {len(fa)} and {len(fb)}")
        sys.exit(2)
    todo = sorted(fa)[: a.events or None]
    tot = {}
    for e in todo:
        x, y = event(ta, fa[e]), event(tb, fb[e])
        if set(x) != set(y):
            print("different collections")
            sys.exit(2)
        for c in x:
            s = tot.setdefault(c, dict(a=0, b=0, only_a=0, only_b=0, events_differ=0))
            oa, ob = x[c] - y[c], y[c] - x[c]
            s["a"] += sum(x[c].values())
            s["b"] += sum(y[c].values())
            s["only_a"] += sum(oa.values())
            s["only_b"] += sum(ob.values())
            s["events_differ"] += bool(oa or ob)
            for side, o in (("a", oa), ("b", ob)):
                for item in list(o)[: a.show]:
                    print("only", side, "event", e, c, item)
    same = all(s["only_a"] == s["only_b"] == 0 for c, s in tot.items() if c != "end points")
    for c, s in sorted(tot.items()):
        print(f"{c:40s} a={s['a']:9d} b={s['b']:9d} only_a={s['only_a']:7d} only_b={s['only_b']:7d} events_differ={s['events_differ']}")
    print(f"{len(todo)} events:", "identical inside the window" if same else "DIFFERENT inside the window")
    if a.json:
        json.dump({"events": len(todo), "identical": same, "collections": tot}, open(a.json, "w"), indent=1)
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
