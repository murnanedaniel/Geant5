#!/usr/bin/env python3
"""Navigation in the ECals, in percent of the event loop: the bound of a slab navigator (docs/ideas.md, X23).

  python3 bench/telemetry/navigation_share.py <stacks_ctx.tsv.gz>

Input: the context pass of bench/jobs/profile_stack_node.sh. A sample counts if the step is in an ECal and its stack holds navigation code.
It goes to the first group that matches:
  safety    distance to the nearest boundary (ComputeSafety), asked by multiple scattering and by transportation
  locate    which volume a point is in, and the new touchable
  step      distance to the next boundary
  other     the rest of the navigation
Samples without a root frame are left out, as on the page.
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remaining

NAV = re.compile(r"Navigat|G4SafetyHelper|G4Touchable|G4VSolid|DistanceToIn|DistanceToOut|G4TransportationManager::.*Safety")
GROUPS = [("safety", r"ComputeSafety|SafetyHelper|RecheckDistance"), ("locate", r"LocateGlobalPoint|LevelLocate|Touchable|SetGeometricallyLimited"),
          ("step", r"ComputeStep|CheckNextStep|DistanceTo")]
head, rows = remaining.load(sys.argv[1])
good = [r for r in rows if not r[3].startswith("[cut]")]
total = sum(r[0] for r in good)
share, leaf = collections.Counter(), collections.defaultdict(collections.Counter)
inside = collections.Counter()
for n, particle, place, stack in good:
    if "ECal" not in place:
        continue
    who = "e-/e+" if particle in ("e-", "e+") else particle if particle in ("gamma", "neutron") else "other"
    inside[who] += n
    if not NAV.search(stack):
        continue
    group = next((g for g, pattern in GROUPS if re.search(pattern, stack)), "other")
    if "G5SlabWalk" in stack and "G4SteppingManager" not in stack:
        group = "inside the slab walk"
    share[who, group] += n
    leaf[who][stack.split(";")[-1].split("@")[0]] += n
print("samples %d, without a root frame %d" % (sum(r[0] for r in rows), sum(r[0] for r in rows) - total))
for who in ("e-/e+", "gamma", "neutron", "other"):
    parts = {g: 100 * c / total for (w, g), c in share.items() if w == who}
    err = 100 * sum(c for (w, g), c in share.items() if w == who) ** .5 / total
    print("%-8s all steps in the ECals %5.2f  navigation %5.2f +- %.2f  %s" % (who, 100 * inside[who] / total, sum(parts.values()), err, "  ".join("%s %.2f" % k for k in sorted(parts.items(), key=lambda k: -k[1]))))
    print("         " + ", ".join("%s %.2f" % (k[:60], 100 * c / total) for k, c in leaf[who].most_common(5)))
print("all      navigation %.2f" % (100 * sum(share.values()) / total))
