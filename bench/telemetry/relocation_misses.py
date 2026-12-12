#!/usr/bin/env python3
"""Causes of the ECal plane exits whose next volume is not the neighbour, from the G5_NAV_EXIT lines of the shadow mode of wp6/nav-miss-log.

  python3 bench/telemetry/relocation_misses.py <exits.txt.gz>

Each miss goes to the first cause that applies:
  stopped       the kinetic energy is zero at the end of the step: the track stops, and Transportation does not relocate it
  turned back   the normal part of the final direction is zero or points back into the slab (H1)
  near a side   the end point lies within 0.005 mm of a side of the slab or of its neighbour, or outside the neighbour (H2)
  other
The sampled exits to the neighbour are sorted the same way, for comparison.
"""
import collections
import gzip
import re
import sys

KV = re.compile(r"(\w+)=(\S+)")
SIDES = ("sideU", "sideW", "nSideU", "nSideW")


def near_side(f):
    return min(float(f[k]) for k in SIDES) < 0.005


def cause(f):
    if float(f["ekin"]) == 0.0: return "stopped"
    if float(f["dn_final"]) <= 0.0: return "turned back"
    if near_side(f): return "near a side"
    return "other"


def main():
    tab = {"miss": collections.Counter(), "ok": collections.Counter()}
    rel, cls, flags = collections.Counter(), collections.Counter(), collections.Counter()
    ex = collections.defaultdict(list)
    for l in gzip.open(sys.argv[1], "rt"):
        if "G5_NAV_EXIT" not in l: continue
        body = l.split("G5_NAV_EXIT ", 1)[1]
        kind = body.split()[0]
        f = dict(KV.findall(body))
        c = cause(f)
        tab[kind][c] += 1
        if kind != "miss": continue
        rel[(c, f["rel"])] += 1
        cls[(c, f["class"])] += 1
        flags[(float(f["ekin"]) == 0.0, float(f["dn_final"]) <= 0.0, near_side(f))] += 1
        if len(ex[c]) < 3: ex[c].append(body.strip()[:420])
    for kind in ("miss", "ok"):
        n = sum(tab[kind].values())
        print("%s: %d" % (kind, n))
        for c, v in tab[kind].most_common(): print("  %-12s %5d  %5.1f%%" % (c, v, 100. * v / n))
    print("misses by cause and volume chosen:")
    for (c, r), v in sorted(rel.items()): print("  %-12s %-10s %d" % (c, r, v))
    print("misses by cause and class:")
    for (c, k), v in sorted(cls.items()): print("  %-12s class %s %d" % (c, k, v))
    print("misses by (stopped, turned back, near a side):")
    for k, v in sorted(flags.items()): print("  %s %d" % (k, v))
    for c in ex:
        print("examples, %s:" % c)
        for e in ex[c]: print("  " + e)


if __name__ == "__main__":
    main()
