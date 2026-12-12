#!/usr/bin/env python3
"""Simulated pools for event_batches.py: how often the check with single events asked passes a pool of single events, and how often it
passes a pool with the default batch int(sqrt(events / threads)).

    sim_event_batches.py [pools per case]       (300 by default)

Threads take the next batch from a shared queue when they are free. Event times are lognormal (sigma 0.6), so threads end with different
counts as in the real pools. The last batch of a process is the rest.
"""
import heapq
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from event_batches import verdict

LAYOUTS = [(16, 16, 1024), (64, 4, 256), (128, 2, 128), (16, 16, 2048), (16, 16, 64)]   # processes, threads, events per process


def counts(events, threads, b, rng):
    free = [(rng.random() * 0.1, t) for t in range(threads)]
    heapq.heapify(free)
    c, left = [0] * threads, events
    while left:
        t0, t = heapq.heappop(free)
        k = min(b, left)
        left -= k
        c[t] += k
        heapq.heappush(free, (t0 + sum(rng.lognormvariate(0, 0.6) for _ in range(k)), t))
    return c


def found(c):
    """event_batches.multiples from the counts of one process."""
    b = max(1, int(math.sqrt(sum(c) // len(c))))
    fits = lambda k: sum(x % k == 0 for x in c)
    return b, fits(b), len(c), [k for k in range(2, max(c) + 1) if fits(k) >= len(c) - 1]


def main():
    n, rng = int(sys.argv[1]) if len(sys.argv) > 1 else 300, random.Random(1)
    for procs, threads, ev in LAYOUTS:
        b, rate = int(math.sqrt(ev // threads)), {}
        for name, size in (("single", 1), ("default", b)):
            ok = sum(not verdict("1", [found(counts(ev, threads, size, rng)) for _ in range(procs)], [ev / threads] * procs)[0] for _ in range(n))
            rate[name] = ok / n
        print("%dx%d at %d events per process (default batch %d): passes %.3f of single-event pools, %.3f of default-batch pools"
              % (procs, threads, ev, b, rate["single"], rate["default"]))


if __name__ == "__main__":
    main()
