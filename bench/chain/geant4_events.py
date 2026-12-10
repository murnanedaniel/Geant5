#!/usr/bin/env python3
"""Does every <dir>/<i>/edm4hep.root hold N events?   geant4_events.py <dir> --files F --events N   (in the pinned image)"""
import argparse
import sys

import uproot

ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("--files", type=int, required=True)
ap.add_argument("--events", type=int, required=True)
a = ap.parse_args()
n = [uproot.open("%s/%d/edm4hep.root" % (a.base, i))["events"].num_entries for i in range(a.files)]
print("Geant4 files: %d, events in each: %s" % (len(n), sorted(set(n))))
sys.exit(0 if n == [a.events] * a.files else 1)
