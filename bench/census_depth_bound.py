#!/usr/bin/env python3
"""Upper bound on what fewer levels in the calorimeter hierarchy can save (docs/benchmarks/field_navigation.md).

    census_depth_bound.py <stacks_ctx.tsv.gz> <census.json> <directory of bench/telemetry/remaining.py>

Work that depends on the number of levels, from the call stacks: locating after a boundary, creating and copying
touchables, locating at the start of a track, the history the slab walk builds, and its two translations per plane.
Work in the slice itself (ComputeStep, safety, locating in the same volume) does not depend on it.
"""
import collections, json, sys
sys.path.insert(0, sys.argv[3])
from remaining import load, row_of

_, rows = load(sys.argv[1])
N = sum(n for n, _p, _s, st in rows if not st.startswith("[cut]"))
CAL = ("ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap")
c = collections.Counter()
for n, _p, s, st in rows:
    if st.startswith("[cut]"):
        continue
    q, leaf = row_of(st), st.rsplit(";", 1)[-1]
    if q.startswith("navigation"):
        c["navigation", s] += n
        where = s if s in CAL else "start" if s == "no track" else None
        if where == "start":
            c["volume" if "GetVolume" in leaf else "start", "start"] += n
        elif where and "TouchableHistory::GetVolume" in leaf:
            c["volume", s] += n
        elif where and "LocateGlobalPointAndSetup@" in st:
            c["locate", s] += n
        elif where and "Touchable" in leaf:
            c["touchable", s] += n
        elif where and "G4VoxelNavigation::ComputeStep" in st:
            c["mother", s] += n
    elif q == "slab walk: geometry and bookkeeping":
        if "History" in leaf:
            c["walk history", s] += n
        elif "GetTranslation" in leaf:
            c["walk translation", s] += n
pct = {k: 100 * v / N for k, v in c.items()}
depth = json.load(open(sys.argv[2]))["depth"]
for k, v in depth.items():
    t = sum(v["all"])
    if t and "Cal" in k:
        print("%-42s steps by depth %s" % (k.split("!")[-1], {i: round(x / t, 3) for i, x in enumerate(v["all"]) if x > 0.002 * t}))
print("\n%% of event-loop CPU    %s" % "  ".join(CAL + ("start",)))
kinds = ["locate", "touchable", "volume", "mother", "start", "walk history", "walk translation"]
for k in ["navigation"] + kinds:
    print("%-18s" % k, "  ".join("%9.2f" % pct.get((k, s), 0) for s in CAL + ("start",)))
# the slices are at depth 5 in all four calorimeters: two levels go, the inner stave and the layer
frac = dict.fromkeys(CAL + ("start",), 2 / 5)
every = {"ECalBarrel": 8, "ECalEndcap": 8, "HCalBarrel": 4, "HCalEndcap": 4}  # one plane in so many ends a layer
g = lambda k, s: pct.get((k, s), 0)
best = wide = allof = 0
for s in CAL + ("start",):
    f = frac[s]
    rest = f * (g("touchable", s) + g("start", s) + g("walk history", s)) + g("mother", s) + 0.5 * g("walk translation", s)
    layer = g("locate", s) * (2 / (2 * every[s] + 2) if s in every else 0)  # 4 level changes become 2 at a layer end
    best += layer + rest
    wide += f * (g("locate", s) + g("volume", s)) + rest
    allof += sum(g(k, s) for k in kinds)
print("\nall work that touches the hierarchy          %.2f%%" % allof)
print("bound, every part falls with the level count %.2f%%" % wide)
print("bound, locating saves at layer ends only     %.2f%%" % best)
