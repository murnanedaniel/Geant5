#!/usr/bin/env python3
"""Split the node time of packed stages (results of stage.py) into parts that add up to the outer time.

    stage_split.py <result.json> ...

Per unit, and averaged over the units, all in node-ms per event of the stage:
  start     first container start of the stage to the start of the unit's process
  cpu       user and system time of the unit's process tree, as if 128 cores did the work of all units
  wait      the rest of the process wall time: cores that had no runnable work of the stage (I/O, locks, reclaim,
            serial parts, too few threads)
  teardown  end of the process to the end of its container
  tail      end of the container to the last exit of the stage
The node's busy time (/proc/stat) is printed next to the sum, split by the same clock: before the median process start,
until the median process end, and after it. It includes the containers' file system and all other processes.
"""
import json
import statistics
import sys

print("%-28s %6s | %6s %6s %6s %8s %6s | %5s %5s %5s %6s | %s"
      % ("stage", "outer", "start", "cpu", "wait", "teardown", "tail", "b.pre", "b.run", "b.end", "iowait", "sys share of cpu"))
for path in sys.argv[1:]:
    r = json.load(open(path))
    u = [x for x in r["per_unit"] if x.get("rc") == 0 and x.get("rc_container") == 0]   # as stage.py counts units that ended well
    if len(u) != len(r["per_unit"]):
        print("%-28s incomplete: %d of %d units ended well, not split" % (path[-28:], len(u), len(r["per_unit"])))
        continue
    n = r["events_total"]   # all units ended well; stage.py --events-total for a short last unit, else events per unit x units
    if r["one_container"]:
        print("%-28s %6.2f one container" % (path[-28:], r["node_ms_per_event_outer"]))
        continue
    t0, t1 = min(x["container_start"] for x in u), max(x["container_end"] for x in u)
    ms = lambda s: 1000.0 * s / n
    mean = lambda f: ms(statistics.mean(f(x) for x in u))
    cpu = ms(sum(x["user_s"] + x["sys_s"] for x in u) / 128)
    run = mean(lambda x: x["end"] - x["start"])
    parts = (mean(lambda x: x["start"] - t0), cpu, run - cpu, mean(lambda x: x["container_end"] - x["end"]),
             mean(lambda x: t1 - x["container_end"]))
    a, b = statistics.median(x["start"] for x in u), statistics.median(x["end"] for x in u)
    s = [r["series_base"]] + r["series"]
    busy = [0.0, 0.0, 0.0]
    for p, q in zip(s, s[1:]):
        m = 0.5 * (p[0] + q[0])
        busy[0 if m < a else 1 if m < b else 2] += (q[1] - p[1]) / 100.0 / 128
    print("%-28s %6.2f | %6.2f %6.2f %6.2f %8.2f %6.2f | %5.2f %5.2f %5.2f %6.2f | %.0f%%"
          % (path.split("/")[-1], ms(t1 - t0), *parts, *[ms(x) for x in busy], ms((s[-1][2] - s[0][2]) / 100.0 / 128),
             100 * sum(x["sys_s"] for x in u) / sum(x["sys_s"] + x["user_s"] for x in u)))
