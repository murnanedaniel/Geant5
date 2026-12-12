#!/usr/bin/env python3
"""Two runs in one process with chunks (docs/benchmarks/chunked_output.md): the chunk state must start again with every run.

    chunk_runs_test.py run <empty dir>     (in the image, with G5_DD4HEP_PREFIX on a DD4hep with the patch edm4hep-output-chunks,
                                             and the preload of the Geant4 libraries that the build needs)
    chunk_runs_test.py check <dir>         (in the image, without the preload: podio reads the chunks)

A muon gun, 2 threads, two runs of 5 events each (a macro with /run/beamOn twice; DDSim ignores commandsPostRun here), chunks of 3 events. Twice: one file name for
both runs, where the chunk numbers go on (0 to 3), and FilesByRun, where each run starts at chunk 0. Every chunk must hold the events its
G5_CHUNK line names, and its frame runs the run number of its own events. Last line "RUNS GOOD" or "RUNS BAD: ...", exit status 0 if good.
"""
import glob
import os
import re
import subprocess
import sys

CHILD = r"""
import sys
import DDG4
setup = DDG4.Geant4.setupEDM4hepOutput
def chunks(self, name, output):
    act = setup(self, name, output)
    act.EventsPerFile = 3
    act.FilesByRun = sys.argv[2] == "byrun"
    return act
DDG4.Geant4.setupEDM4hepOutput = chunks
from DDSim.DD4hepSimulation import DD4hepSimulation
s = DD4hepSimulation()
s.compactFile = ["/opt/odd/xml/OpenDataDetector.xml"]
s.enableGun = True
s.gun.particle = "mu-"
s.gun.energy = 10000
s.numberOfEvents = 5
s.numberOfThreads = 2
s.outputFile = sys.argv[1]
s.runType = "run"
s.macroFile = sys.argv[3]
sys.exit(s.run())
"""


def run(d, mode):
    out = os.path.join(d, mode, "out.edm4hep.root")
    os.makedirs(os.path.dirname(out))
    mac = os.path.join(d, mode, "two.mac")
    with open(mac, "w") as f:
        f.write("/run/beamOn 5\n/run/beamOn 5\n")
    with open(os.path.join(d, mode, "log.txt"), "w") as log:
        rc = subprocess.call([sys.executable, "-c", CHILD, out, mode, mac], stdout=log, stderr=subprocess.STDOUT, cwd=os.path.dirname(out))
    with open(os.path.join(d, mode, "rc.txt"), "w") as f:
        f.write("%d\n" % rc)
    print("%s: ddsim exit %d" % (mode, rc))
    return rc


def check(d, mode):
    from podio.root_io import Reader
    rc = int(open(os.path.join(d, mode, "rc.txt")).read())
    bad = [] if rc == 0 else ["%s: ddsim exit %d" % (mode, rc)]
    closed = re.findall(r"G5_CHUNK closed file=(\S+) events=(\d+)", open(os.path.join(d, mode, "log.txt")).read())
    names = [os.path.basename(f) for f, _ in closed]
    if mode == "byrun":
        want = ["out.edm4hep.run%08d.chunk%04d.root" % (r, k) for r in (0, 1) for k in (0, 1)]
    else:
        want = ["out.edm4hep.chunk%04d.root" % k for k in range(4)]
    if names != want:
        bad.append("%s: chunks %s, expected %s" % (mode, names, want))
    files = sorted(os.path.basename(p) for p in glob.glob(os.path.join(d, mode, "*.root")))
    if files != sorted(want):
        bad.append("%s: files %s" % (mode, files))
    for (f, n), name in zip(closed, names):
        r = Reader(f)
        ev = r.get("events")
        runs = set()
        for i in range(len(ev)):
            frame = ev[i]   # the frame must live while its collections are read
            runs.add(int(frame.get("EventHeader")[0].getRunNumber()))
        run_frames = [fr.get_parameter("runNumber") for fr in r.get("runs")] if "runs" in r.categories else []
        print("%s %s events=%d runs of events=%s runs frame=%s" % (mode, name, len(ev), sorted(runs), run_frames))
        if len(ev) != int(n) or len(runs) != 1 or run_frames != [runs.pop() if runs else None]:
            bad.append("%s: %s" % (mode, name))
    return bad


def main():
    what, d = sys.argv[1], sys.argv[2]
    if what == "run":
        return 1 if any([run(d, "one"), run(d, "byrun")]) else 0
    bad = check(d, "one") + check(d, "byrun")
    print(("RUNS BAD: " + "; ".join(bad)) if bad else "RUNS GOOD: chunks start again with every run, in one file name and with FilesByRun")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
