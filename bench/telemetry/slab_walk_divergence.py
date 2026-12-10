#!/usr/bin/env python3
"""First difference between stock and slab walk, event by event, from --slab-walk-log of runs of one event each.

  slab_walk_divergence.py <dir> --events 0 1 2 ... [--json out.json]      # <dir>/off_<i>/ and <dir>/walk_<i>/

Up to the first difference both runs have drawn the same random numbers (the engine state is in every line), so the
only differences are those of rounding. If rounding is the cause of the first difference, the positions of the points
just before it are already apart by much more than one rounding error. If the walk does something that Geant4 does
not, the first difference comes out of points that agree to about 1e-9 mm: this is reported as ABRUPT.
"""
import argparse
import json
import os
import statistics


def first_difference(a, b, window=2000):
    n, recent, biggest = 0, [], 0.0
    with open(a) as f, open(b) as g:
        for x, y in zip(f, g):
            if x != y:
                u, v = x.split(), y.split()
                if u[:4] != v[:4] or u[9] != v[9]:
                    return n, biggest, max(recent[-window:] or [0.0]), x.strip(), y.strip()
                d = max(abs(float(p) - float(q)) for p, q in zip(u[4:7], v[4:7]))
            else:
                d = 0.0
            n += 1
            biggest = max(biggest, d)
            recent.append(d)
            if len(recent) > 2 * window:
                del recent[:window]
    return n, biggest, max(recent[-window:] or [0.0]), None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--events", type=int, nargs="+", required=True, help="event numbers")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = []
    for i in a.events:
        row = {"event": i}
        for p in ("gamma", "neutron"):
            x, y = (os.path.join(a.dir, "%s_%d" % (m, i), p + "_0.txt") for m in ("off", "walk"))
            n, biggest, before, u, v = first_difference(x, y)
            row[p] = {"equal_points": n, "max_dpos_mm": biggest, "max_dpos_last_points_mm": before, "stock": u, "walk": v}
        # Photons and neutrons of an event share one engine: the event has diverged when either log has.
        row["max_dpos_mm"] = max(row[p]["max_dpos_mm"] for p in ("gamma", "neutron"))
        row["diverged"] = any(row[p]["stock"] for p in ("gamma", "neutron"))
        row["abrupt"] = row["diverged"] and row["max_dpos_mm"] < 1e-8
        out.append(row)
        print("event %3d equal points: photon %7d neutron %6d  largest dpos before: %.2g mm%s" % (
            i, row["gamma"]["equal_points"], row["neutron"]["equal_points"], row["max_dpos_mm"],
            "" if row["diverged"] else "  no difference", ) + ("  ABRUPT" if row["abrupt"] else ""))
    print("events %d, diverged %d, abrupt %d, equal photon points %d, equal neutron points %d, median largest dpos %.2g mm" % (
        len(out), sum(r["diverged"] for r in out), sum(r["abrupt"] for r in out), sum(r["gamma"]["equal_points"] for r in out),
        sum(r["neutron"]["equal_points"] for r in out), statistics.median(r["max_dpos_mm"] for r in out)))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
