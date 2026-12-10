#!/usr/bin/env python3
"""Compare the interaction points of two runs written by --slab-walk-log (stack/ddsim_golden.py).

  python3 bench/telemetry/slab_walk_points.py <reference dir> <candidate dir>

Both runs must have used one thread, the same events and the same seed. Each line of a log is a step that did not end
on a volume boundary (or ended the track): event, track id, process, track status, position, time, energy and a hash
of the random engine after the step. Equal hashes mean that the run has drawn the same random numbers up to that point.
For every event the tool gives the number of points, the points up to the first one whose track, process, status or
engine state differs, and the largest difference of position, time and energy over those equal points.
"""
import glob
import os
import sys


def load(path):
    events = {}
    with open(path) as f:
        for line in f:
            w = line.split()
            events.setdefault(int(w[0]), []).append(((w[1], w[2], w[3], w[9]), [float(x) for x in w[4:9]]))
    return events


def main():
    ref, cand = sys.argv[1:3]
    bad = 0
    for path in sorted(glob.glob(os.path.join(ref, "*_0.txt"))):
        name = os.path.basename(path)
        a, b = load(path), load(os.path.join(cand, name)) if os.path.exists(os.path.join(cand, name)) else {}
        if not b:
            print("%-14s not in the candidate" % name)
            continue
        for ev in sorted(a):
            x, y = a[ev], b.get(ev, [])
            n, dpos, dt, de = 0, 0.0, 0.0, 0.0
            for (ka, va), (kb, vb) in zip(x, y):
                if ka != kb:
                    break
                n += 1
                dpos = max(dpos, max(abs(p - q) for p, q in zip(va[:3], vb[:3])))
                dt = max(dt, abs(va[3] - vb[3]))
                de = max(de, abs(va[4] - vb[4]))
            same = n == len(x) == len(y)
            bad += not same
            print("%-14s event %d points %d / %d equal %d%s  max difference: position %.3g mm, time %.3g ns, energy %.3g MeV"
                  % (name, ev, len(x), len(y), n, "" if same else " DIFFERENT", dpos, dt, de))
            if not same and n < min(len(x), len(y)):
                print("   first difference:\n    ", x[n], "\n    ", y[n])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
