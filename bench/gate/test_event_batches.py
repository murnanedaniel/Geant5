#!/usr/bin/env python3
"""Cases for event_batches.py: which runs pass as batches and which as single events."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from event_batches import mean_per_thread, multiples, verdict

BATCHES = [72, 64, 64, 56] * 4            # 1,024 events on 16 threads, all multiples of 8
SINGLE = [61, 67, 63, 65] * 4
REST = [72, 64, 64, 56] * 3 + [72, 64, 69, 51]   # two threads off: no pool with batches of 8 looks like this
TWO = [62, 66] * 8
CASES = [("batches of two", TWO, "1", False), ("batches of two", TWO, "default", False), ("batches", BATCHES, "default", True), ("batches", BATCHES, "1", False), ("single", SINGLE, "1", True), ("single", SINGLE, "default", False),
         ("two threads off", REST, "default", False), ("too short", [1] * 16, "1", False), ("too short", [1] * 16, "default", False)]
# Pools of short processes, 16 events on 4 threads as in the 64 x 4 identity test of job 63028059: single events give 4, 4, 4, 4 now and then.
SHORT_SINGLE = [[3, 4, 4, 5]] * 5 + [[4, 4, 4, 4], [2, 4, 4, 6]]
SHORT_BATCHES = [[4, 4, 4, 4], [2, 4, 4, 6], [4, 4, 6, 2], [6, 4, 2, 4]]   # every process a multiple of 2: batches of two
POOLS = [("short, single events", SHORT_SINGLE, "1", True, 2), ("short, batches of two", SHORT_BATCHES, "1", False, 0),
         ("one short process that can't tell", [[4, 4, 4, 4]], "1", False, 0), ("long and short mixed", [SINGLE, [4, 4, 4, 4], [3, 4, 4, 5]], "1", True, 1),
         # Few threads, as in the pools of jobs 63031521 and 63031522: 128 events on 2 threads, 256 on 4. One thread may hold the rest,
         # so the other thread's count always fits, and 64, 64, 64, 64 fits batches of 64.
         ("128 x 2, single events", [[62, 66], [61, 67], [58, 70], [64, 64]], "1", True, 4),
         ("128 x 2, batches of two", [[62, 66], [64, 64], [60, 68]], "1", False, 0),
         ("64 x 4, single events", [[61, 62, 66, 67], [61, 63, 65, 67], [61, 61, 62, 72], [64, 64, 64, 64]], "1", True, 1),
         ("64 x 4, batches of two", [[62, 62, 66, 66], [64, 64, 64, 64], [60, 64, 64, 68]], "1", False, 0)]


def main():
    wrong = []
    with tempfile.TemporaryDirectory() as d:
        def write(counts, k=0):
            p = os.path.join(d, "bench%d.json" % k)
            with open(p, "w") as f:
                json.dump({"events": [{"thread": t} for t, n in enumerate(counts) for _ in range(n)]}, f)
            return p
        for name, counts, asked, good in CASES:
            p = write(counts)
            if (not verdict(asked, [multiples(p)], [mean_per_thread(p)])[0]) is not good:
                wrong.append("%s as %s" % (name, asked))
        for name, procs, asked, good, short in POOLS:
            ps = [write(c, k) for k, c in enumerate(procs)]
            bad, n = verdict(asked, [multiples(p) for p in ps], [mean_per_thread(p) for p in ps])
            if (not bad) is not good or n != short:
                wrong.append("%s as %s (%s, %d too short)" % (name, asked, bad, n))
    print("%d cases, wrong: %s" % (len(CASES) + len(POOLS), ", ".join(wrong) or "none"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
