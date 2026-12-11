"""Idle time at the end of the event loop, calculated from the measured wall time of every event.

  python3 schedule.py <pool directory of the workers' bench.json> [...]

Events are handed out in their order, in batches, to the thread that is free first. Every event keeps its measured time, so the calculation doesn't
know that threads run faster while their neighbour on the core is idle. The idle time is per event of the node, in node-ms.
"""
import glob
import heapq
import json
import math
import os
import sys


def idle(times, threads, batch):
    free = [0.0] * threads
    for i in range(0, len(times), batch):
        heapq.heappush(free, heapq.heappop(free) + sum(times[i:i + batch]))
    return sum(max(free) - t for t in free) / threads


print("| pool | batch | calculated, node-ms | single events, node-ms |\n|---|---|---|---|")
for d in sys.argv[1:]:
    files = sorted(glob.glob(os.path.join(d, "*.json")))
    assert files, d
    a = b = total = 0.0
    for f in files:
        ev = sorted(json.load(open(f))["events"], key=lambda e: e["event"])
        th, t = len({e["thread"] for e in ev}), [e["cycle_wall_s"] for e in ev]
        size = int(math.sqrt(len(t) // th))
        a, b, total = a + idle(t, th, size), b + idle(t, th, 1), total + len(t)
    # mean over the processes, which run side by side, divided by all events of the node
    print("| %s | %d | %.2f | %.2f |" % ("/".join(d.rstrip("/").split("/")[-2:]), size, 1000 * a / len(files) / total, 1000 * b / len(files) / total))
