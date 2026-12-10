#!/usr/bin/env python3
"""What is under G4PropagatorInField in the calorimeters and the muon system, in percent of the event loop.

  python3 bench/telemetry/propagator_rest.py <stacks_ctx.tsv.gz>

Input and limits as for navigation_share.py: samples without a root frame are left out, and a sample is sorted by the names in its stack.
  self      the propagator's own function
  driver    integration driver, chord finder, stepper
  navigation, locator (with what lies below it)
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remaining

head, rows = remaining.load(sys.argv[1])
good = [r for r in rows if not r[3].startswith("[cut]")]
total = sum(r[0] for r in good)
c = collections.Counter()
for n, particle, place, stack in good:
    f = [x.split("@")[0] for x in stack.split(";")]
    at = [k for k, x in enumerate(f) if "G4PropagatorInField" in x]
    if not at or not re.search("Cal|Muon", place):
        continue
    c["all"] += n
    below = f[at[-1] + 1:]
    if not below:
        c["self"] += n
    elif "Locator" in below[0] or "Intersect" in below[0]:
        c["locator"] += n
        loc = [k for k, x in enumerate(f) if "Locator" in x]
        rest = f[loc[-1] + 1:] if loc else []
        if rest and re.search("Navig", ";".join(rest)):
            c["  locator: navigation below"] += n
        elif rest and re.search("Driver|G5Zero|ChordFinder", rest[0]):
            c["  locator: driver below"] += n
        else:
            c["  locator: own function and track copies"] += n
    elif re.search("Driver|ChordFinder|Stepper|G5Zero", below[0]):
        c["driver"] += n
    elif re.search("Navig|Safety", below[0]):
        c["navigation"] += n
    else:
        c["other"] += n
for k, v in c.most_common():
    print("%-42s %.2f" % (k, 100 * v / total))
