#!/usr/bin/env python3
"""Causes of the ECal plane exits whose next volume is not the neighbour, from the G5_NAV_EXIT lines of the shadow mode of wp6/nav-miss-log.

  python3 bench/telemetry/relocation_misses.py <exits.txt.gz>

Each miss goes to the first group that applies:
  stopped             the kinetic energy is zero at the end of the step. Transportation still relocates, but does not hand the new
                      touchable to the track, so the logged volume is the slice the step started in
  outside neighbour   the end point lies outside the sides of the neighbour slice
  within 0.005 mm     the end point lies within 0.005 mm of a side of either slice (H2 as predicted)
  turned back         the normal part of the final direction is zero or points back into the slice (H1 as predicted)
  other
The flags of H1 and H2 as predicted are also counted for every miss, whatever its group.
The sampled exits to the neighbour are sorted the same way, for comparison.
"""
import collections
import gzip
import re
import sys

KV = re.compile(r"(\w+)=(\S+)")
SIDES = ("sideU", "sideW", "nSideU", "nSideW")


def outside_neighbour(f):
    return min(float(f["nSideU"]), float(f["nSideW"])) < 0.0


def within(f):
    return min(abs(float(f[k])) for k in SIDES) < 0.005


def cause(f):
    if float(f["ekin"]) == 0.0: return "stopped"
    if outside_neighbour(f): return "outside neighbour"
    if within(f): return "within 0.005 mm"
    if float(f["dn_final"]) <= 0.0: return "turned back"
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
        flags[("H1 turned back", float(f["dn_final"]) <= 0.0 and float(f["dn_start"]) > 0.0)] += 1
        flags[("H2 within 0.005 mm", within(f))] += 1
        flags[("class 0 and H1", f["class"] == "0" and float(f["dn_final"]) <= 0.0 and float(f["dn_start"]) > 0.0)] += 1
        flags[("class 0", f["class"] == "0")] += 1
        if len(ex[c]) < 3: ex[c].append(body.strip()[:420])
    for kind in ("miss", "ok"):
        n = sum(tab[kind].values())
        print("%s: %d" % (kind, n))
        for c, v in tab[kind].most_common(): print("  %-12s %5d  %5.1f%%" % (c, v, 100. * v / n))
    print("misses by cause and volume chosen:")
    for (c, r), v in sorted(rel.items()): print("  %-12s %-10s %d" % (c, r, v))
    print("misses by cause and class:")
    for (c, k), v in sorted(cls.items()): print("  %-12s class %s %d" % (c, k, v))
    print("flags over all misses:")
    for k, v in sorted(flags.items()): print("  %s %d" % (k, v))
    for c in ex:
        print("examples, %s:" % c)
        for e in ex[c]: print("  " + e)


if __name__ == "__main__":
    main()
