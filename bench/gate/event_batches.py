#!/usr/bin/env python3
"""Did Geant4 hand out the events in batches of the size that was asked for?

  python3 bench/gate/event_batches.py default|1 <bench.json of a worker> [...]

Geant4 gives a thread a batch of events at a time, by default int(sqrt(events / threads)). With batches of b events every thread ends with a multiple
of b, but for the one that gets the rest. default: every process has to show this. 1: no process may show it. Short runs with default batches of one
event can't be told apart and fail.
"""
import json
import math
import sys
from collections import Counter


def multiples(path):
    """(default batch, threads with a multiple of it, threads)"""
    events = json.load(open(path))["events"]
    count = Counter(e["thread"] for e in events)
    b = max(1, int(math.sqrt(len(events) // len(count))))
    return b, sum(n % b == 0 for n in count.values()), len(count)


def verdict(asked, found):
    bad = []
    for i, (b, k, threads) in enumerate(found):
        if b < 2:
            bad.append("process %d: the default batch is one event" % i)
        elif asked == "default" and k < threads - 1:
            bad.append("process %d: only %d of %d threads have a multiple of %d events" % (i, k, threads, b))
        elif asked == "1" and k >= threads - 1:
            bad.append("process %d: still batches of %d events" % (i, b))
    return bad


def main():
    asked, found = sys.argv[1], [multiples(p) for p in sys.argv[2:]]
    if asked not in ("default", "1") or not found:
        sys.exit(__doc__)
    bad = verdict(asked, found)
    print("BATCHES " + ("as asked (%s)" % asked if not bad else "WRONG: " + "; ".join(bad[:3])))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
