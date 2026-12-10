#!/usr/bin/env python3
"""Do --zero-field and --constant-field stop a run that is not the one its code repeats? Run inside the image, with G5_PLUGIN_PATH set.

  python3 bench/gate/zero_field_refusals.py <HepMC input> <scratch dir>

One event per case: the normal configuration has to finish with the shortened code in use, and every other case has to end with an
error, with the message of the check that is tested and without a finished event loop.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STACK = os.path.join(HERE, "..", "..", "stack")
SOLENOID = '<field type="solenoid" name="Second" inner_field="1*tesla" outer_field="0*tesla" zmax="100*mm" inner_radius="50*mm" outer_radius="60*mm"/>'
CONSTANT = '<field name="Extra" type="ConstantField" field="magnetic"><strength x="0" y="0" z="0.1*tesla"/></field>'
# name, field added to the detector file, stepper, other driver, threads, expected message (None: the run has to finish)
CASES = [
    ("normal", None, None, False, 1, None),
    ("second solenoid", SOLENOID, None, False, 1, "the field is not one solenoid with constant values"),
    ("constant field on top", CONSTANT, None, False, 1, "the field is not one solenoid with constant values"),
    ("other stepper", None, "CashKarpRKF45", False, 1, "the stepper, the equation of motion or the first fraction"),
    ("other driver", None, None, True, 1, "no global chord finder with G4IntegrationDriver"),
    ("other stepper, 4 threads", None, "CashKarpRKF45", False, 4, "the stepper, the equation of motion or the first fraction"),
]


def worker(stepper, driver, argv):
    sys.path.insert(0, STACK)
    import ddsim_golden as g
    build = g.build

    def changed(a):
        a.zero_field = a.constant_field = None
        sim = build(a)
        if stepper:
            sim.field.stepper = stepper
        if driver:
            sim.action.run = ("G5ZeroFieldOtherDriverAction/G5ZeroFieldOtherDriver", {})
        sim.action.run = ("G5ZeroFieldRunAction/G5ZeroField", {"Check": 0, "Constant": 1})
        return sim

    if stepper or driver:
        g.build = changed
    sys.exit(g.main(argv))


def main():
    if sys.argv[1] == "--worker":
        worker(sys.argv[2], sys.argv[3] == "1", sys.argv[4:])
    source, scratch = sys.argv[1:3]
    stock = os.environ.get("G5_ODD_COMPACT", "/opt/odd/xml/OpenDataDetector.xml")
    runs = []
    for i, (name, field, stepper, driver, threads, message) in enumerate(CASES):
        d = os.path.join(scratch, "case%d" % i)
        os.makedirs(d, exist_ok=True)
        compact = stock
        if field:
            shutil.copytree(os.path.dirname(os.path.dirname(stock)), os.path.join(d, "odd"), dirs_exist_ok=True)
            compact = os.path.join(d, "odd", "xml", os.path.basename(stock))
            text = open(compact).read()
            assert text.count("</fields>") == 1
            open(compact, "w").write(text.replace("</fields>", field + "</fields>"))
        cmd = [sys.executable, os.path.abspath(__file__), "--worker", stepper or "", str(int(driver)), "--input", source, "--output", os.path.join(d, "out.root"),
               "--events", "1", "--threads", str(threads), "--seed", "1001", "--slab-walk", "both", "--zero-field", "on", "--constant-field", "on", "--compact", compact]
        runs.append((name, message, d, subprocess.Popen(cmd, stdout=open(os.path.join(d, "log.txt"), "w"), stderr=subprocess.STDOUT)))
    bad = 0
    for name, message, d, p in runs:
        rc = p.wait()
        log = open(os.path.join(d, "log.txt"), errors="replace").read()
        finished = "G5_DDSIM_DONE rc=0" in log
        refused = re.search(r"G5_ZERO_FIELD REFUSED: (.*)", log)
        used = re.search(r"G5_ZERO_FIELD mode=on .*shortened=([1-9]\d*) differ=0", log)
        constant = re.search(r"G5_CONSTANT_FIELD mode=on .*shortened=([1-9]\d*) differ=0", log)
        if message is None:
            ok = rc == 0 and finished and bool(used) and bool(constant) and not refused
        else:
            ok = rc != 0 and not finished and not used and bool(refused) and message in refused[1]
        bad += not ok
        print("%-26s %s rc=%d finished=%s shortened=%s refused: %s" % (name, "ok " if ok else "BAD", rc, finished, used[1] if used else "-", refused[1] if refused else "-"))
    print("%d cases, %d wrong" % (len(runs), bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
