#!/usr/bin/env python3
"""Cases for event_batches.py: which runs pass as batches and which as single events."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from event_batches import multiples, verdict

BATCHES = [72, 64, 64, 56] * 4            # 1,024 events on 16 threads, all multiples of 8
SINGLE = [61, 67, 63, 65] * 4
REST = [72, 64, 64, 56] * 3 + [72, 64, 69, 51]   # two threads off: no pool with batches of 8 looks like this
TWO = [62, 66] * 8
CASES = [("batches of two", TWO, "1", False), ("batches of two", TWO, "default", False), ("batches", BATCHES, "default", True), ("batches", BATCHES, "1", False), ("single", SINGLE, "1", True), ("single", SINGLE, "default", False),
         ("two threads off", REST, "default", False), ("too short", [1] * 16, "1", False), ("too short", [1] * 16, "default", False)]


def main():
    wrong = []
    with tempfile.TemporaryDirectory() as d:
        for name, counts, asked, good in CASES:
            p = os.path.join(d, "bench.json")
            with open(p, "w") as f:
                json.dump({"events": [{"thread": t} for t, n in enumerate(counts) for _ in range(n)]}, f)
            if (not verdict(asked, [multiples(p)])) is not good:
                wrong.append("%s as %s" % (name, asked))
    print("%d cases, wrong: %s" % (len(CASES), ", ".join(wrong) or "none"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
