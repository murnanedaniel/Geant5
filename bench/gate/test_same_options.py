#!/usr/bin/env python3
"""Tests of same_options.py on made-up log lines: only the tested option may differ."""
import os
import subprocess
import sys
import tempfile

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "same_options.py")
DONE = "G5_DDSIM_DONE rc=0 wall_s=1.0 user_s=1.0 sys_s=0.1 events=64 threads=16"
OFF, LIMIT = "G5_WINDOW off", "G5_WINDOW limit_ns=25.5 actions=16 stopped=%d born_late=1"
WALK = ["G5_SLAB_WALK %s tracks=9 geant4_steps=9 walks=5 planes_crossed=7 stopped_at_window=0" % k for k in ("gamma", "neutron")]
IDLE = [w.replace("planes_crossed=7", "planes_crossed=0") for w in WALK]
LEAN = ["G5_ELECTRON_MANAGER %s mode=lean tracks=9 steps=9 steps_at_rest=0 step_lengths_asked=9 left_out=9" % k for k in ("e-", "e+")]
NULL = ["G5_NULLFIELD set ECalBarrel (logical ECalBarrel): 20000 surface points with zero field"] * 2


def run(a, b, tested="electron_manager"):
    with tempfile.TemporaryDirectory() as d:
        for n, workers in (("a", a), ("b", b)):
            open(os.path.join(d, n), "w").write("\n".join(l for w in workers for l in w) + "\n")
        return subprocess.run([sys.executable, TOOL, os.path.join(d, "a"), os.path.join(d, "b"), "--tested"] + tested.split(),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


ref = [[OFF, DONE] + WALK] * 2
lean = [w + LEAN for w in ref]
cases = [
    ("only the tested option differs", run(ref, lean), True),
    ("the sides can be swapped", run(lean, ref), True),
    ("counts do not matter", run([[LIMIT % i, DONE] for i in (1, 2)], [[LIMIT % i, DONE] + LEAN for i in (3, 4)]), True),
    ("null field on one side", run(ref, [w + NULL for w in lean]), False),
    ("time limit on one side", run(ref, [[LIMIT % 1, DONE] + WALK + LEAN] * 2), False),
    ("walk on one side", run([[OFF, DONE]] * 2, lean), False),
    ("walk without a crossing", run(ref, [[OFF, DONE] + IDLE + LEAN] * 2), False),
    ("tested option equal", run(ref, ref), False),
    ("another option tested", run(ref, lean, "slab_walk"), False),
    ("one worker without the option", run(ref, [lean[0], ref[0]]), False),
    ("other number of events", run(ref, [[l.replace("events=64", "events=32") for l in w] for w in lean]), False),
    ("other number of workers", run(ref, lean + lean[:1]), False),
    ("failed worker", run(ref, [lean[0], [l.replace("rc=0", "rc=1") for l in lean[1]]]), False),
    ("no line about the limit", run(ref, [[DONE] + WALK + LEAN] * 2), False),
]


def tag(workers):
    return [["w%d/log.txt:%s" % (i, l) for l in w] for i, w in enumerate(workers)]


moved = tag(lean)
moved[1] = [l for l in moved[1] if "MANAGER" not in l]
moved[0] += [l for l in moved[0] if "MANAGER" in l]
cases += [
    ("lines with the worker", run(tag(ref), tag(lean)), True),
    ("one worker printed the lines of two", run(tag(ref), moved), False),
    ("only one of e- and e+", run(ref, [w + LEAN[:1] for w in ref]), False),
    ("some lines without a worker", run(tag(ref), [tag(lean)[0], lean[1]]), False),
]
READ = "G5_READOUT window_ns=25 events=%d particles_in=9 particles_out=8"
ZERO = ["G5_ZERO_FIELD mode=on threads=16 calls=9 outside=8 shortened=7 differ=0"]
CONST = ["G5_CONSTANT_FIELD mode=on threads=16 calls=9 one_step=6 loop=1 stock=2 points_outside=3 shortened=7 differ=0"]
HCAL = ["G5_HCAL_WALK mode=on gamma_planes=9 neutron_planes=0"]
zero = [w + ZERO for w in ref]
cases += [
    ("zero field on one side", run(ref, zero, "zero_field"), True),
    ("zero field differs untested", run(ref, [w + ZERO for w in lean]), False),
    ("zero field never used", run(ref, [w + [ZERO[0].replace("shortened=7", "shortened=0")] for w in ref], "zero_field"), False),
    ("zero-field check with a difference", run(ref, [w + [ZERO[0].replace("differ=0", "differ=2")] for w in ref], "zero_field"), False),
    ("zero field in check mode", run(ref, [w + [ZERO[0].replace("mode=on", "mode=check")] for w in ref], "zero_field"), False),
    ("zero field without a count", run(ref, [w + [ZERO[0].replace("shortened=7 ", "")] for w in ref], "zero_field"), False),
    ("constant field tested", run(zero, [w + CONST for w in zero], "constant_field"), True),
    ("constant field differs untested", run(ref, [w + ZERO + CONST for w in ref], "zero_field"), False),
    ("constant field never used", run(ref, [w + [CONST[0].replace("shortened=7", "shortened=0")] for w in ref], "constant_field"), False),
    ("constant field in check mode", run(ref, [w + [CONST[0].replace("mode=on", "mode=check")] for w in ref], "constant_field"), False),
    ("hcal walk tested", run(zero, [w + HCAL for w in zero], "hcal_walk"), True),
    ("hcal walk differs untested", run(ref, [w + ZERO + HCAL for w in ref], "zero_field"), False),
    ("hcal walk never used", run(ref, [w + [HCAL[0].replace("=9", "=0")] for w in ref], "hcal_walk"), False),
    ("hcal walk in one worker", run(ref, [ref[0] + HCAL, ref[1]], "hcal_walk"), False),
    ("readout window on both sides", run([w + [READ % (i + 1)] for i, w in enumerate(ref)], [w + ZERO + [READ % 5] for w in ref], "zero_field"), True),
    ("readout window on one side", run(ref, [w + ZERO + [READ % 5] for w in ref], "zero_field"), False),
    ("another readout window", run([w + [READ % 5] for w in ref], [w + ZERO + [(READ % 5).replace("=25 ", "=30 ")] for w in ref], "zero_field"), False),
    ("readout window without events", run([w + [READ % 0] for w in ref], [w + ZERO + [READ % 0] for w in ref], "zero_field"), False),
    ("two tested options", run(ref, [w + NULL for w in zero], "zero_field null_field"), True),
    ("one of two tested options equal", run(ref, zero, "zero_field null_field"), False),
    ("nothing tested, equal", run(ref, ref, "nothing"), True),
    ("nothing tested, one option differs", run(ref, zero, "nothing"), False),
]
bad = [name for name, got, want in cases if got != want]
print("%d cases, wrong: %s" % (len(cases), bad or "none"))
sys.exit(1 if bad else 0)
