#!/usr/bin/env python3
"""Did Geant4 hand out the events in batches of the size that was asked for?

  python3 bench/gate/event_batches.py default|1 <bench.json of a worker> [...]

Geant4 gives a thread a batch of events at a time, by default int(sqrt(events / threads)). With batches of b events every thread ends with a multiple
of b, but for the one that gets the rest. default: the counts of every process have to agree with the
default size. They may agree with smaller batches too, and the output says so. 1: no process may show it, for the default size or any other from 2
up. With 16 threads single events look like batches of two in about 1 of 4,000 processes, and then the pool fails although nothing is wrong. Short
runs with default batches of one event can't be told apart and fail.
A process with fewer than SHORT events per thread on average is too short to tell by itself: single events often give counts such as 4, 4, 4, 4.
So is a process with fewer than FEW threads: one thread may hold the rest, so with two threads the count of the other is always a size that fits,
and with four, counts such as 64, 64, 64, 64 are common. Batches are set for the whole pool, so such processes fail only if every one of them
agrees with one batch size of 2 or more. Otherwise the output counts them as too few events or threads to tell.
"""
import json
import math
import sys
from collections import Counter

SHORT = 16
FEW = 8


def multiples(path):
    """(default batch, threads with a multiple of it, threads, all sizes from 2 up that the run could have had)"""
    events = json.load(open(path))["events"]
    count = Counter(e["thread"] for e in events)
    b = max(1, int(math.sqrt(len(events) // len(count))))
    fits = lambda k: sum(n % k == 0 for n in count.values())
    return b, fits(b), len(count), [k for k in range(2, max(count.values()) + 1) if fits(k) >= len(count) - 1]


def mean_per_thread(path):
    events = json.load(open(path))["events"]
    return len(events) / len({e["thread"] for e in events})


def verdict(asked, found, per_thread=None):
    """Faults, and the number of short processes that agree with a batch size but can't tell (per_thread: mean events per thread of each)."""
    bad, short = [], []
    per_thread = per_thread or [SHORT] * len(found)
    for i, (b, k, threads, sizes) in enumerate(found):
        if b < 2:
            bad.append("process %d: the default batch is one event" % i)
        elif asked == "default" and k < threads - 1:
            bad.append("process %d: only %d of %d threads have a multiple of %d events" % (i, k, threads, b))
        elif asked == "1" and sizes and (per_thread[i] < SHORT or threads < FEW):
            short.append((i, set(sizes)))
        elif asked == "1" and sizes:
            bad.append("process %d: looks like batches of %d events" % (i, sizes[-1]))
    n_short = sum(1 for m, f in zip(per_thread, found) if m < SHORT or f[2] < FEW)
    if short and len(short) == n_short and set.intersection(*(z for _, z in short)):
        k = max(set.intersection(*(z for _, z in short)))
        bad.append("all %d short processes look like batches of %d events" % (n_short, k))
    return bad, (0 if bad else len(short))


def main():
    asked, found = sys.argv[1], [multiples(p) for p in sys.argv[2:]]
    if asked not in ("default", "1") or not found:
        sys.exit(__doc__)
    per_thread = [mean_per_thread(p) for p in sys.argv[2:]]
    bad, short = verdict(asked, found, per_thread)
    if bad:
        print("BATCHES WRONG: " + "; ".join(bad[:3]))
    elif asked == "1" and short:
        print("BATCHES single events: %d of %d processes too few events per thread or threads to tell, the others agree with no batch of two or more" % (short, len(found)))
    elif asked == "1":
        print("BATCHES single events: the counts agree with no batch of two or more")
    else:
        print("BATCHES the counts agree with batches of %s, smaller batches not excluded" % ", ".join(str(b) for b in sorted({f[0] for f in found})))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
