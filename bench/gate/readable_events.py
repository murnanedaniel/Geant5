#!/usr/bin/env python3
"""Read back EDM4hep files: each has to be complete and hold the expected number of events. Run inside the image.

  python3 bench/gate/readable_events.py <events per file> <file> [<file> ...]

The first, the middle and the last event are read with all their collections. Exits with 0 only if every file passes.
"""
import sys

import ROOT
from podio.root_io import Reader


def problem(path, want):
    f = ROOT.TFile.Open(path)
    if not f or f.IsZombie() or f.TestBit(ROOT.TFile.kRecovered):
        return "not closed properly"
    f.Close()
    events = Reader(path).get("events")
    if len(events) != want:
        return "%d events, not %d" % (len(events), want)
    for i in sorted({0, want // 2, want - 1}):
        frame = events[i]
        names = list(frame.getAvailableCollections())
        if not names or sum(len(frame.get(n)) for n in names) == 0:
            return "event %d is empty" % i
    return None


def main():
    want, bad = int(sys.argv[1]), 0
    for path in sys.argv[2:]:
        try:
            p = problem(path, want)
        except Exception as e:  # whatever the reader raises, the file does not pass
            p = "%s: %s" % (type(e).__name__, str(e)[:200])
        if p:
            bad += 1
            print("%s: %s" % (path, p))
    n = len(sys.argv) - 2
    print("READ BACK: %d of %d files good, %d events each" % (n - bad, n, want))
    sys.exit(1 if bad or not n else 0)


if __name__ == "__main__":
    main()
