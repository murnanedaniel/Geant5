#!/usr/bin/env python3
"""Tests of the null-field check of options_active.py on made-up logs: every thread must set every volume."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from options_active import drop_per_calorimeter, dropped_electrons, late_hits_finish, null_field_lines, official_options  # noqa: E402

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
TWO = ASK % "0.3,when made" + "G5_EM_THREAD id=0 plates=96,72 e-:Steel235=A\nG5_EM_THREAD id=1 plates=96,72 e-:Steel235=%s\n" + "G5_EM_THREAD_END id=0 dropped=5\nG5_EM_THREAD_END id=1 dropped=%d\n" + COUNT % 12
each = [("two threads", TWO % ("A", 7), 12), ("one thread idle", TWO % ("A", 0), 0), ("another model on one thread", TWO % ("B", 7), 0),
        ("the sum is another", TWO % ("A", 6), 0), ("no lines of the threads", ASK % "0.3,when made" + COUNT % 12, 0)]
bad += [name for name, log, want in each if dropped_electrons(log, 0.3, 2) != want]
cases += each
NEW = TWO.replace("0.3,when made", "0,when made") + "G5_EM_DROP any_MeV=%s deep_MeV=%s factor=1 on=%d\n"
TEXT = "deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3"
ALL, OFF = "0.3,0.3,0.3,0.3", "0,0,0,0"
limits = [("limits per calorimeter", NEW % ("A", 7, OFF, ALL, 1), TEXT, 12), ("without the distance", NEW % ("A", 7, ALL, OFF, 1), TEXT, 0),
          ("one calorimeter missing", NEW % ("A", 7, OFF, "0.3,0.3,0.3,0", 1), TEXT, 0), ("one thread idle, per calorimeter", NEW % ("A", 0, OFF, ALL, 1), TEXT, 0),
          ("stock, drop asked", "", TEXT, 0), ("stock, none asked", "", "none", -1), ("drop, none asked", NEW % ("A", 7, OFF, ALL, 1), "none", 0)]
bad += [name for name, log, text, want in limits if drop_per_calorimeter(log, text, 2) != want]
cases += limits
END = ("G5_WINDOW_FINISH rule=%d tracks=3 steps=209\nG5_ZERO_FIELD mode=on threads=%d calls=83 outside=77 shortened=75 differ=0\n"
       "G5_ELECTRON_MANAGER e- mode=lean tracks=23 steps=56 steps_at_rest=0 step_lengths_asked=12 left_out=21\nG5_ELECTRON_MANAGER e+ mode=%s tracks=7 steps=11 steps_at_rest=6 step_lengths_asked=35 left_out=40\n")
official = [("official", END % (2, 2, "lean"), True), ("rule visit", END % (1, 2, "lean"), False), ("one thread", END % (2, 1, "lean"), False),
            ("stock positrons", END % (2, 2, "stock"), False), ("no lines", "", False)]
bad += [name for name, log, want in official if official_options(log, 2) != want]
cases += official
LATE = "G5_WINDOW limit_ns=%s actions=%d stopped=15 born_late=13\nG5_WINDOW_FINISH rule=%d tracks=%d steps=9\n"
late = [("finishing tracks explain the late hits", LATE % ("25.5", 42, 2, 2400), 110, True), ("more late hits than such tracks", LATE % ("25.5", 42, 2, 2400), 121, False),
        ("stock", "", 36000, False), ("a thread without the limit", LATE % ("25.5", 41, 2, 2400), 5, False), ("another limit", LATE % ("50", 42, 2, 2400), 5, False),
        ("rule visit", LATE % ("25.5", 42, 1, 2400), 5, False), ("no track finishes a hit, one late hit", LATE % ("25.5", 42, 2, 0), 1, False)]
bad += [name for name, log, n, want in late if late_hits_finish(log, 25.5, 42, n, 64, 1280)[0] != want]
cases += late
print("%d cases, wrong: %s" % (len(cases), bad or "none"))
sys.exit(1 if bad else 0)
