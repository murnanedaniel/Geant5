#!/usr/bin/env python3
"""Tests of the null-field check of options_active.py on made-up logs: every thread must set every volume."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from options_active import dropped_electrons, null_field_lines  # noqa: E402

ASKED = "ECalBarrel,ECalEndcap,HCalBarrel"
THREAD = ["G5_NULLFIELD set %s (logical %s): 20000 surface points with zero field" % (n, n)
          for n in ("ECalBarrel", "ECalEndcap_endcap", "ECalEndcap_endcap", "HCalBarrel")]
SKIP = ["G5_NULLFIELD skip HCalBarrel: 3 of 20000 surface points have a field (max 0.003); left unchanged"]
cases = [
    ("two threads", THREAD * 2, ASKED, True),
    ("one volume only, as asked", THREAD[3:] * 2, "HCalBarrel", True),
    ("stock", [], ASKED, False),
    ("only the first volume", THREAD[:1] * 2, ASKED, False),
    ("one volume missing in one thread", THREAD + THREAD[:3], ASKED, False),
    ("a volume skipped", THREAD * 2 + SKIP, ASKED, False),
    ("one thread of two", THREAD[:1] + THREAD[3:], "ECalBarrel,HCalBarrel", False),
    ("no field in the job", ["G5_NULLFIELD no world or no global field; nothing changed"] * 2, ASKED, False),
    ("a name that matches nothing", THREAD * 2, ASKED + ",Muon", False),
]
bad = [name for name, log, asked, want in cases if null_field_lines("\n".join(log), asked, 2)[1] != want]
ASK = "G5_EM_SETTINGS apply_cuts=0 lowest_electron_keV=1 electron_floor_MeV=%s\n"
COUNT = "G5_EM_SETTINGS stopped_when_made=%d\n"
drops = [
    ("as asked", ASK % "0.3,when made" + COUNT % 12, 12),
    ("another limit", ASK % "0.1,when made" + COUNT % 12, 0),
    ("limit in tracking", ASK % "0.3,in tracking" + COUNT % 12, 0),
    ("nothing dropped", ASK % "0.3,when made" + COUNT % 0, 0),
    ("stock", "", 0),
]
bad += [name for name, log, want in drops if dropped_electrons(log, 0.3) != want]
cases += drops
print("%d cases, wrong: %s" % (len(cases), bad or "none"))
sys.exit(1 if bad else 0)
