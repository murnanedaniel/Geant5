#!/usr/bin/env python3
"""Rate of a second-pass layout from the bench.json of its processes.

    two_rate.py <physics events per Geant4 event> <layout dir with p*/bench.json> [expected processes] [expected Geant4 events]

Steady rate: sum over processes of threads x later events / their cycle time, where the first event of each thread is
left out. Second figure: the longest event loop of the processes over all events. Stops if a process or event is missing.
"""
import glob
import json
import sys

k = int(sys.argv[1])
files = sorted(glob.glob(sys.argv[2] + "/p*/bench.json"))
if len(sys.argv) > 3 and len(files) != int(sys.argv[3]):
    raise SystemExit("%d of %s processes have a result" % (len(files), sys.argv[3]))
rate, cpu, n, loops = 0.0, 0.0, 0, []
for path in files:
    with open(path) as f:
        b = json.load(f)
    events = b["events"]
    if len(sys.argv) > 4 and len(events) != int(sys.argv[4]):
        raise SystemExit("%s has %d of %s events" % (path, len(events), sys.argv[4]))
    later = [e for e in events if e["cycle_wall_s"] != e["wall_s"]]
    threads = len(events) - len(later)
    if later:
        rate += k * threads * len(later) / sum(e["cycle_wall_s"] for e in later)
    cpu += b["event_loop_process_cpu_s"]
    n += k * len(events)
    loops.append(b["event_loop_wall_s"])
print(sys.argv[2].rstrip("/").split("/")[-1], "processes", len(files), "events", n,
      "node-ms/event steady %.1f" % (1e3 / rate if rate else -1), "by longest loop %.1f" % (1e3 * max(loops) / n),
      "cpu-s/event %.2f" % (cpu / n))
