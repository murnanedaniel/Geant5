#!/usr/bin/env python3
"""Are two Geant4 output files the same inside the readout window? Run inside the image, on outputs of readout_window.

  same_window.py <a.root> <b.root> [--json out.json]

Events are paired on the event number (the first entry of a number counts: one-thread ddsim writes every event
twice). Every item is compared as a member of a multiset, on the stored values bit by bit:
  particles                PDG code, birth time, vertex, momentum, generator status, charge, mass, spin
  particle parents         the particle with all its parents
  particle daughters       the particle with all its daughters
  tracker and muon hits    cell, energy, time, path length, quality flags, position, momentum, particle
  calorimeter cells        cell, energy, position
  contributions            cell, PDG code, energy, time, step position, particle
  end of the track         end point, momentum there, simulator status. Apart: a time limit changes it by construction
A particle named by a link counts with the fields of the first line. Not compared: the order of the items, and the
event header, which holds a time stamp. A branch of these collections that is not read here is an error.
Exit code 0 only if everything but "end of the track" agrees in every event.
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


V3 = ("x", "y", "z")
BIRTH = ["PDG", "time", *("vertex." + x for x in V3), *("momentum." + x for x in V3), "generatorStatus", "charge", "mass", *("spin." + x for x in V3)]
END = [*("endpoint." + x for x in V3), *("momentumAtEndpoint." + x for x in V3), "simulatorStatus"]
HIT = ["cellID", "eDep", "time", "pathLength", "quality", *("position." + x for x in V3), *("momentum." + x for x in V3)]
CELL = ["cellID", "energy", *("position." + x for x in V3)]
PART = ["PDG", "energy", "time", *("stepPosition." + x for x in V3)]


def fields(t, c, names, links=()):
    """The names that the file has. Stops at a stored field that neither `names` nor `links` covers."""
    have = {k.split("/")[1][len(c) + 1:] for k in t.keys() if k.startswith(c + "/")}
    left = have - set(names) - {x + y for x in links for y in ("_begin", "_end")}
    if left or not set(names) <= have:
        raise SystemExit("%s: fields not covered %s, fields missing %s" % (c, sorted(left), sorted(set(names) - have)))
    return names


def event(t, i):
    out = {}
    m = "MCParticles/MCParticles."
    fields(t, "MCParticles", BIRTH + END, ("parents", "daughters"))
    key = rows(*[get(t, m + x, i) for x in BIRTH])
    out["particles"] = Counter(key)
    out["end of the track"] = Counter(zip(key, rows(*[get(t, m + x, i) for x in END])))
    for link in ("parents", "daughters"):
        b, e = get(t, m + link + "_begin", i), get(t, m + link + "_end", i)
        to = get(t, f"_MCParticles_{link}/_MCParticles_{link}.index", i)
        out["particle " + link] = Counter((k, tuple(sorted(key[o] for o in to[x:y]))) for k, x, y in zip(key, b, e))
    names = sorted({k.split("/")[0] for k in t.keys()})
    for c in names:
        if c.startswith("_") or c == "MCParticles":
            continue
        p = f"{c}/{c}."
        if p + "eDep" in t:
            own = get(t, f"_{c}_particle/_{c}_particle.index", i)
            h = rows(*[get(t, p + x, i) for x in fields(t, c, HIT)])
            out[c] = Counter((x, key[o]) for x, o in zip(h, own))
        elif p + "contributions_begin" in t:
            q = f"{c}Contributions"
            h = rows(*[get(t, p + x, i) for x in fields(t, c, CELL, ("contributions",))])
            b, e = get(t, p + "contributions_begin", i), get(t, p + "contributions_end", i)
            idx = get(t, f"_{c}_contributions/_{c}_contributions.index", i)
            own = get(t, f"_{q}_particle/_{q}_particle.index", i)
            part = rows(*[get(t, f"{q}/{q}.{x}", i) for x in fields(t, q, PART)])
            out[c + " contributions"] = Counter((cell[0], part[j], key[own[j]]) for cell, x, y in zip(h, b, e) for j in idx[x:y])
            out[c + " cells"] = Counter(h)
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
    same = all(s["only_a"] == s["only_b"] == 0 for c, s in tot.items() if c != "end of the track")
    for c, s in sorted(tot.items()):
        print(f"{c:40s} a={s['a']:9d} b={s['b']:9d} only_a={s['only_a']:7d} only_b={s['only_b']:7d} events_differ={s['events_differ']}")
    print(f"{len(todo)} events:", "identical inside the window" if same else "DIFFERENT inside the window")
    if a.json:
        json.dump({"events": len(todo), "identical": same, "collections": tot}, open(a.json, "w"), indent=1)
    sys.exit(0 if same else 1)


if __name__ == "__main__":
    main()
