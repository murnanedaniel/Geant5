#!/usr/bin/env python3
"""Private and shared memory of the simulation processes of a pool. Run in the same container as bench.py (bench/jobs/memory_node.sh).

  python3 bench/memory_map.py <result.json> [--period 15] [--detail 4]

Every period it reads smaps_rollup of each process that runs ddsim_golden.py, and smaps of the first few, until SIGTERM. Figures in MiB:
private_dirty  written by this process alone         shared_dirty  written, then shared since a fork and not written again
private_clean, shared_clean  file pages (libraries)  pss  its part of all pages, so the sum over processes is the memory in use
"""
import argparse
import json
import os
import re
import signal
import time

KEYS = {"Rss": "rss", "Pss": "pss", "Private_Dirty": "private_dirty", "Private_Clean": "private_clean", "Shared_Dirty": "shared_dirty", "Shared_Clean": "shared_clean"}


def processes():
    """pid -> tag of the worker, for all processes that run the steering script"""
    out = {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                cmd = open("/proc/%s/cmdline" % p).read().split("\0")
            except OSError:
                continue
            if len(cmd) > 3 and cmd[1].endswith("ddsim_golden.py") and "--output" in cmd:
                out[int(p)] = os.path.basename(os.path.dirname(cmd[cmd.index("--output") + 1]))
    return out


def rollup(pid):
    d = {}
    for line in open("/proc/%d/smaps_rollup" % pid):
        k, _, v = line.partition(":")
        if k in KEYS:
            d[KEYS[k]] = int(v.split()[0]) / 1024.0
    return d


def kind(name):
    if not name or name.startswith("[anon") or name == "[heap]":
        return "heap"
    if name.startswith("["):
        return "stack" if name.startswith("[stack") else "kernel"
    return "library" if ".so" in name else "other file"


def detail(pid):
    """sums per kind of mapping: anonymous memory, libraries, stacks"""
    out, now = {}, None
    for line in open("/proc/%d/smaps" % pid):
        if re.match(r"[0-9a-f]+-[0-9a-f]+ ", line):
            f = line.split(None, 5)
            now = out.setdefault(kind(f[5].strip() if len(f) > 5 else ""), dict.fromkeys(KEYS.values(), 0.0))
        else:
            k, _, v = line.partition(":")
            if k in KEYS:
                now[KEYS[k]] += int(v.split()[0]) / 1024.0
    return out


def node():
    d = {l.split(":")[0]: int(l.split()[1]) / 1048576.0 for l in open("/proc/meminfo")}
    return {k: round(d[k], 2) for k in ("MemTotal", "MemAvailable", "Shmem", "AnonPages", "PageTables", "Cached")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("result")
    ap.add_argument("--period", type=float, default=15.0)
    ap.add_argument("--detail", type=int, default=4)
    a = ap.parse_args()
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    samples, t0, unread = [], time.monotonic(), 0
    while not stop:
        found, row = processes(), {"t_s": round(time.monotonic() - t0, 1), "node_gib": node(), "workers": []}
        seen = set()
        for pid, tag in sorted(found.items(), key=lambda x: (x[1], x[0])):
            try:
                w = dict(rollup(pid), tag=tag, pid=pid)
                if len(seen | {tag}) <= a.detail:
                    seen.add(tag)
                    w["kinds"] = detail(pid)
                row["workers"].append(w)
            except OSError:
                unread += 1
        samples.append(row)
        with open(a.result + ".part", "w") as f:
            json.dump({"schema": "geant5-memory-map/1", "period_s": a.period, "unread": unread, "samples": samples}, f, default=lambda x: round(x, 2))
        os.replace(a.result + ".part", a.result)
        end = time.monotonic() + a.period
        while not stop and time.monotonic() < end:
            time.sleep(0.2)


if __name__ == "__main__":
    main()
