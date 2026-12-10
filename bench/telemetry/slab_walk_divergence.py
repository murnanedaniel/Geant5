#!/usr/bin/env python3
"""First difference between stock and slab walk, event by event, from --slab-walk-log of runs of one event each.

  slab_walk_divergence.py <dir> --events 0 1 2 ... [--arm walk|nudge] [--json out.json]   # <dir>/off_<i>/, <dir>/<arm>_<i>/

Up to the first difference both runs have drawn the same random numbers (the engine state is in every line), so the
only differences are those of rounding. If rounding is the cause of the first difference, the positions of the points
just before it are already apart by much more than one rounding error. If the walk does something that Geant4 does
not, the first difference comes out of points that agree to about 1e-9 mm: this is reported as ABRUPT.
The position difference itself can also jump from one point to the next ("largest jump": the largest ratio to the
largest difference before it). A shower does that too, so the control is --arm nudge: stock Geant4 with every start
moved by one rounding error. The walk is in order if its jumps are like those of the control.
"""
import argparse
import collections
import itertools
import json
import os
import statistics


STEPS = (1e-9, 1e-8, 1e-6, 1e-4, 1e-2, 1.0)    # mm: where the position difference first passes each of these


FLOOR, FACTOR = 1e-9, 100.0   # a jump: from d to more than FACTOR * max(d, FLOOR). FLOOR is above the rounding of both arms.


class Jumps:
    """Counts the points and lists the jumps of the position difference, in four classes: the point follows another
    point of the same track ("same", the flight that the walk makes) or is the first of a track ("new", compared with
    the largest difference so far); the difference before was below FLOOR ("low") or above it ("high").
    A point without any difference cannot jump, and the two arms have very different numbers of them: they are counted
    as "equal" only. "fresh": the point before on the same track was exactly equal and this one is not, so the flight
    itself made the difference."""
    def __init__(self):
        self.points, self.found, self.of, self.top, self.fresh = collections.Counter(), [], {}, 0.0, 0.0

    def add(self, n, u, d):
        old = self.of.get(u[1])
        pre = self.top if old is None else old
        c = ("new" if old is None else "same") + ("_low" if pre < FLOOR else "_high")
        if d == 0.0 and (old is None or old == 0.0):
            c = "equal"
        elif old == 0.0:
            c, self.fresh = "fresh", max(self.fresh, d)
        self.points[c] += 1
        if d > FACTOR * max(pre, FLOOR):
            self.found.append({"class": c, "point": n, "track": int(u[1]), "process": u[2], "from_mm": pre, "to_mm": d})
        self.of[u[1]] = d
        self.top = max(self.top, d)


def first_difference(a, b, before=20, after=5):
    """Walk both logs to the first line with another track, volume or engine state. Returns the numbers of the json
    file, with the lines around the first difference of both runs and the first line above each value of STEPS."""
    r = {"equal_points": 0, "max_dpos_mm": 0.0, "max_fresh_mm": 0.0, "jump": 0.0, "jump_point": None, "passes_mm": {}, "stock": None, "walk": None, "context": None}
    last, open_rows, jumps = collections.deque(maxlen=before), [], Jumps()
    r["points"], r["jumps"] = jumps.points, jumps.found
    with open(a) as f, open(b) as g:
        for x, y in itertools.zip_longest(f, g, fillvalue=""):
            u, v = x.split(), y.split()
            if not x or not y or u[:4] != v[:4] or u[9] != v[9]:     # one log ended, or another point
                r.update(stock=x.strip() or "end of log", walk=y.strip() or "end of log")
                r["context"] = {"first_line": r["equal_points"] - len(last),
                                "stock": [p for p, _ in last] + [x.strip()] + [l.strip() for l in itertools.islice(f, after)],
                                "walk": [q for _, q in last] + [y.strip()] + [l.strip() for l in itertools.islice(g, after)]}
                return r
            for row in open_rows:
                row["stock"].append(x.strip()), row["walk"].append(y.strip())
            open_rows = [row for row in open_rows if len(row["stock"]) < 11]
            d = 0.0 if x == y else max(abs(float(p) - float(q)) for p, q in zip(u[4:7], v[4:7]))
            new = [str(t) for t in STEPS if d > t and str(t) not in r["passes_mm"]]
            if new:     # one entry holds the 8 points before, this point and the 2 after; the others refer to it
                near = list(last)[-8:]
                row = {"point": r["equal_points"], "dpos_mm": d, "before_mm": r["max_dpos_mm"],
                       "stock": [q for q, _ in near] + [x.strip()], "walk": [q for _, q in near] + [y.strip()]}
                open_rows.append(row)
                r["passes_mm"][new[0]] = row
                r["passes_mm"].update({t: {"point": row["point"], "see": new[0]} for t in new[1:]})
            if d > 1e-9 and d / max(r["max_dpos_mm"], 1e-12) > r["jump"]:
                r["jump"], r["jump_point"] = d / max(r["max_dpos_mm"], 1e-12), r["equal_points"]
            jumps.add(r["equal_points"], u, d)
            r["max_fresh_mm"] = jumps.fresh
            r["max_dpos_mm"] = max(r["max_dpos_mm"], d)
            r["equal_points"] += 1
            last.append((x.strip(), y.strip()))
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--events", type=int, nargs="+", required=True, help="event numbers")
    ap.add_argument("--arm", default="walk")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = []
    for i in a.events:
        row = {"event": i}
        for p in ("gamma", "neutron"):
            x, y = (os.path.join(a.dir, "%s_%d" % (m, i), p + "_0.txt") for m in ("off", a.arm))
            row[p] = first_difference(x, y)
        # Photons and neutrons of an event share one engine: the event has diverged when either log has.
        row["max_dpos_mm"] = max(row[p]["max_dpos_mm"] for p in ("gamma", "neutron"))
        row["jump"] = max(row[p]["jump"] for p in ("gamma", "neutron"))
        row["diverged"] = any(row[p]["stock"] for p in ("gamma", "neutron"))
        row["abrupt"] = row["diverged"] and row["max_dpos_mm"] < 1e-8
        out.append(row)
        print("event %3d equal points: photon %7d neutron %6d  largest dpos before: %.2g mm, largest jump %.2g%s" % (
            i, row["gamma"]["equal_points"], row["neutron"]["equal_points"], row["max_dpos_mm"], row["jump"],
            "" if row["diverged"] else "  no difference", ) + ("  ABRUPT" if row["abrupt"] else ""))
    print(a.arm + ": events %d, diverged %d, abrupt %d, equal photon points %d, equal neutron points %d, median largest dpos %.2g mm, largest jump: median %.2g, max %.2g" % (
        len(out), sum(r["diverged"] for r in out), sum(r["abrupt"] for r in out), sum(r["gamma"]["equal_points"] for r in out),
        sum(r["neutron"]["equal_points"] for r in out), statistics.median(r["max_dpos_mm"] for r in out),
        statistics.median(r["jump"] for r in out), max(r["jump"] for r in out)))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
