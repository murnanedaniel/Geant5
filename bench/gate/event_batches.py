#!/usr/bin/env python3
"""Did Geant4 hand out the events in batches of the size that was asked for?

  python3 bench/gate/event_batches.py default|1 <bench.json of a worker> [...]

Geant4 gives a thread a batch of events at a time, by default int(sqrt(events / threads)). With batches of b events every thread ends with a multiple
of b, but for the one that gets the rest. default: the counts of every process have to agree with the
default size. They may agree with smaller batches too, and the output says so. 1: no process may show it, for the default size or any other from 2
up. With 16 threads single events look like batches of two in about 1 of 4,000 processes, and then the pool fails although nothing is wrong. Short
runs with default batches of one event can't be told apart and fail.
"""
import json
import math
import sys
from collections import Counter


def multiples(path):
    """(default batch, threads with a multiple of it, threads, all sizes from 2 up that the run could have had)"""
    events = json.load(open(path))["events"]
    count = Counter(e["thread"] for e in events)
    b = max(1, int(math.sqrt(len(events) // len(count))))
    fits = lambda k: sum(n % k == 0 for n in count.values())
    return b, fits(b), len(count), [k for k in range(2, max(count.values()) + 1) if fits(k) >= len(count) - 1]


def verdict(asked, found):
    bad = []
    for i, (b, k, threads, sizes) in enumerate(found):
        if b < 2:
            bad.append("process %d: the default batch is one event" % i)
        elif asked == "default" and k < threads - 1:
            bad.append("process %d: only %d of %d threads have a multiple of %d events" % (i, k, threads, b))
        elif asked == "1" and sizes:
            bad.append("process %d: looks like batches of %d events" % (i, sizes[-1]))
    return bad


def main():
    asked, found = sys.argv[1], [multiples(p) for p in sys.argv[2:]]
    if asked not in ("default", "1") or not found:
        sys.exit(__doc__)
    bad = verdict(asked, found)
    if bad:
        print("BATCHES WRONG: " + "; ".join(bad[:3]))
    elif asked == "1":
        print("BATCHES single events: the counts agree with no batch of two or more")
    else:
        print("BATCHES the counts agree with batches of %s, smaller batches not excluded" % ", ".join(str(b) for b in sorted({f[0] for f in found})))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
