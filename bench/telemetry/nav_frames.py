#!/usr/bin/env python3
"""Calorimeter navigation and field of some particles, by the frames they sit in.

  python3 bench/telemetry/nav_frames.py <stacks_ctx.tsv.gz> <particles, comma separated> [event-loop node-ms, default 80]

A sample counts if nav_regions.py would call it navigation or field, or if it is a step length of a process inside the slab walk
(nav_regions.py counts those as rest). It goes to the first part that matches:
  walk, process step lengths   a process frame under G5SlabWalkManager::walk: what the slab jump replaced in part
  walk, geometry               the rest under the slab walk manager, outside a Geant4 step: the walk, and frames without
                               the walk frame (translations, slab distances, getters, the start of the track)
  safety                       ComputeSafety, the safety helper
  locate                       relocation after a step: Transportation::PostStepDoIt, LocateGlobalPoint*, the start of a step or track
  propagator                   field propagation, here mostly the zero-field driver in the calorimeters
  step to boundary             Transportation::AlongStepGPIL and Navigator::ComputeStep without a field frame
  transport along step         Transportation::AlongStepDoIt
  other                        navigation leaves without one of these frames
Each part is split by ECal or HCal, and by whether the sample is in a Geant4 step (G4SteppingManager::Stepping), in the slab walk manager or in the electron manager.
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nav_regions as nr

SAFETY = re.compile(r"ComputeSafety|SafetyHelper")
LOCATE = re.compile(r"G4Transportation::PostStepDoIt|LocateGlobalPoint|SetInitialStep|StartTracking")
STEP = re.compile(r"G4Transportation::AlongStepGetPhysicalInteractionLength|G4Navigator::ComputeStep")


def part(fr, leaf):
    if any("G5SlabWalkManager" in x for x in fr) and not any("G4SteppingManager::Stepping" in x for x in fr):
        return "walk, process step lengths" if nr.walk_process(fr) else "walk, geometry"
    if nr.walk_process(fr): return "walk, process step lengths"
    if any(SAFETY.search(x) for x in fr): return "safety"
    if any(LOCATE.search(x) for x in fr): return "locate"
    if any(nr.FIELD.search(x) for x in fr): return "propagator"
    if any(STEP.search(x) for x in fr): return "step to boundary"
    if any("G4Transportation::AlongStepDoIt" in x for x in fr): return "transport along step"
    return "other"


def main():
    sel = set(sys.argv[2].split(","))
    L = float(sys.argv[3]) if len(sys.argv) > 3 else 80.0
    rooted = 0
    c, leaves = collections.Counter(), collections.defaultdict(collections.Counter)
    for n, p, s, fr, leaf in nr.samples(sys.argv[1]):
        if p is None: continue
        rooted += n
        if p not in sel or not nr.CALO.search(s): continue
        if nr.kind(fr, leaf) == "rest" and not nr.walk_process(fr): continue
        if any(nr.TAG.search(x) for x in fr): continue
        k = part(fr, leaf)
        where = "Geant4 step" if any("G4SteppingManager::Stepping" in x for x in fr) else "walk manager" if any("G5SlabWalkManager" in x for x in fr) else "electron manager" if any("G5ElectronManager" in x for x in fr) else "elsewhere"
        c[(k, "ECal" if "ECal" in s else "HCal", where)] += n
        leaves[k][re.sub(r"^\(anonymous namespace\)::", "", leaf).split("(")[0][:50]] += n
    f = L / rooted
    print("%s in the calorimeters: %.2f node-ms (event loop %.0f node-ms)" % (",".join(sorted(sel)), f * sum(c.values()), L))
    tot = collections.Counter()
    for (k, cal, where), v in c.items(): tot[k] += v
    for k, v in tot.most_common():
        print("%6.2f  %s" % (f * v, k))
        for (k2, cal, where), v2 in sorted(c.items(), key=lambda x: -x[1]):
            if k2 == k and f * v2 >= 0.03: print("          %6.2f  %s, %s" % (f * v2, cal, where))
        print("          leaves: " + ", ".join("%s %.2f" % (a, f * b) for a, b in leaves[k].most_common(4)))


if __name__ == "__main__":
    main()
