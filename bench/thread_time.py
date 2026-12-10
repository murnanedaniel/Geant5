#!/usr/bin/env python3
"""Where the thread time of a long throughput run goes, from the result files of bench.py throughput.

  python3 bench/thread_time.py <pool json> ...

Per event, in seconds of thread time, mean over the workers:
  all    threads x time of the event loop
  cpu    CPU time of the event loop
  wait   time without CPU after the first event of a thread, inside or between events: locks, input and output, or the thread not
         scheduled
  ends   the rest: start of the loop, first event of each thread, and the wait for the last events of the worker
The files have no CPU time per event. The first event of each thread is counted with the mean CPU time of the events, so `wait` and
`ends` are estimates: if first events use more CPU, `wait` is too small and `ends` too large. Use it for runs with many events per thread only.
"""
import json
import statistics
import sys

for path in sys.argv[1:]:
    rows = []
    for w in json.load(open(path))["workers"]:
        n, threads, later = w["events"], w["threads"], w["events_in_long_run_estimate"]
        total, cpu = threads * w["loop_wall_s"] / n, w["loop_cpu_s"] / n
        cycles = threads * later / w["long_run_events_per_s"] / n
        wait = cycles - cpu * later / n
        rows.append((total, cpu, wait, total - cpu - wait))
    m = [statistics.mean(r[i] for r in rows) for i in range(4)]
    print("%s\n  all %.2f  cpu %.2f (%.1f%%)  wait %.2f (%.1f%%)  ends %.2f (%.1f%%)" % (
        path, m[0], m[1], 100 * m[1] / m[0], m[2], 100 * m[2] / m[0], m[3], 100 * m[3] / m[0]))
    print("  wait of each worker: " + " ".join("%.2f" % r[2] for r in rows))
