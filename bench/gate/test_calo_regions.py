#!/usr/bin/env python3
"""Cases for calo_regions of stack/ddsim_golden.py: the absorber plate regions belong to the calorimeters whenever
--em-settings makes them (every value but "print")."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "stack"))
from ddsim_golden import CALO_REGIONS, PLATE_REGIONS, calo_regions  # noqa: E402

cases = [(None, CALO_REGIONS), ("print", CALO_REGIONS), ("deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3", CALO_REGIONS + PLATE_REGIONS),
         ("emin=0.3,born=1", CALO_REGIONS + PLATE_REGIONS), ("apply=0", CALO_REGIONS + PLATE_REGIONS)]
wrong = [str(t) for t, want in cases if calo_regions(t) != want]
print("%d cases, wrong: %s" % (len(cases), ", ".join(wrong) or "none"))
sys.exit(1 if wrong else 0)
