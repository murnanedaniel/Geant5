#!/usr/bin/env python3
"""What the threads of the stage's processes do, sampled from /proc on the node, until a stop file appears.

    thread_states.py <out.json> <pattern in the command line> <stop file> [period in s]

Each sample books every thread as running or runnable (R), or sleeping in a kernel function (S or D, /proc/<pid>/wchan),
separately for the main thread and the others. It also books how many threads of a process are in state R at once.
The last values of a thread's CPU time, its time in the run queue (/proc/<pid>/schedstat) and its page faults are kept.
Python 3.6, no packages.
"""
import collections
import json
import os
import sys
import time

out, pattern, stop = sys.argv[1:4]
period = float(sys.argv[4]) if len(sys.argv) > 4 else 0.5
hz = float(os.sysconf("SC_CLK_TCK"))
me = os.getpid()


def read(p):
    with open(p) as f:
        return f.read()


def is_stage(p):
    a = read("/proc/%s/cmdline" % p).split("\0")
    return os.path.basename(a[0]).startswith("python") and "cpu_wrap" not in a[1] and any(pattern in x for x in a[1:5])


states, running, last = collections.Counter(), collections.Counter(), {}
n = unreadable = 0
vm0, known, t0 = read("/proc/vmstat"), {}, time.time()
while not os.path.exists(stop):
    t = time.time()
    for p in os.listdir("/proc"):
        if not p.isdigit() or int(p) == me:
            continue
        try:
            if not known.get(p):
                known[p] = is_stage(p)
            if not known[p]:
                continue
            r = 0
            for k in os.listdir("/proc/%s/task" % p):
                d = "/proc/%s/task/%s/" % (p, k)
                f = read(d + "stat").rsplit(")", 1)[1].split()
                who, w = "main" if k == p else "other", ""
                if f[0] == "R":
                    r += 1
                else:
                    try:
                        w = read(d + "wchan")
                    except OSError:
                        unreadable += 1
                states[who + " " + f[0] + " " + w] += 1
                q = read(d + "schedstat").split()
                last[p + "/" + k] = [who, int(f[11]) / hz, int(f[12]) / hz, int(q[1]) / 1e9, int(f[7]), int(f[9])]
            running[str(r)] += 1
        except (OSError, IndexError, ValueError):
            known.pop(p, None)
    n += 1
    time.sleep(max(0.0, period - (time.time() - t)))
tot = {w: [round(sum(v[i] for v in last.values() if v[0] == w), 2) for i in range(1, 6)] for w in ("main", "other")}
a, b = (dict((l.split()[0], int(l.split()[1])) for l in v.splitlines()) for v in (vm0, read("/proc/vmstat")))
json.dump({"samples": n, "seconds": time.time() - t0, "states": states.most_common(), "threads_running": dict(running),
           "thread_totals_columns": ["user_s", "sys_s", "run_queue_s", "minflt", "majflt"], "thread_totals": tot,
           "threads": len(last), "wchan_unreadable": unreadable,
           "vmstat": {k: b[k] - a[k] for k in b if b[k] != a.get(k, 0)}}, open(out, "w"), indent=1)
