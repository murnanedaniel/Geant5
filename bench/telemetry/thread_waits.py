#!/usr/bin/env python3
"""Why do threads of a throughput pool wait? Sampler for the host, next to a pool of bench.py, and a summary of its output.

  python3 bench/telemetry/thread_waits.py sample <out.json.gz> --procs 16 --threads 16 [--full-every 600]
  python3 bench/telemetry/thread_waits.py report <out.json.gz> <pool.json> <directory with the bench.json of every worker as w000.json, ...>

sample waits for --procs workers (ddsim_golden.py of this user) with at least --threads threads, and ends when they have ended.
  every second      state and core of every thread; for a sleeping thread the kernel function it waits in and the system call
  every 20 s        per thread: CPU time, run-queue delay and time slices (schedstat), context switches, page faults; per NUMA domain the
                    free memory, page cache, shared and anonymous memory; counters of /proc/vmstat for reclaim, compaction, NUMA
  --full-every      per process, the pages in each NUMA domain from numa_maps. Reading it holds the memory lock of the process, so it
                    is rare, and its time is recorded.
report gives for every worker, in seconds of thread time per event: waiting from the stored event times, run-queue delay, and the rest, which is
sleep. Python 3.6 is enough for sample.
"""
import argparse
import collections
import glob
import gzip
import json
import os
import re
import sys
import time

VMSTAT = re.compile(r"^(numa_\w+|pgmigrate_\w+|compact_\w+|allocstall\w*|pgscan_\w+|pgsteal_\w+|thp_\w+|pgfault|pgmajfault|pswp\w+) (\d+)$", re.M)


def text(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def find_workers(threads):
    me, out = os.getuid(), {}
    for d in glob.glob("/proc/[0-9]*"):
        try:
            if os.stat(d).st_uid != me:
                continue
            cmd = text(d + "/cmdline").split("\0")
            if not any(c.endswith("ddsim_golden.py") for c in cmd[:3]) or "--output" not in cmd:
                continue
            if len(os.listdir(d + "/task")) >= threads:
                out[int(d[6:])] = os.path.basename(os.path.dirname(cmd[cmd.index("--output") + 1]))
        except OSError:
            pass
    return out


def stat_fields(pid, tid):
    s = text("/proc/%d/task/%d/stat" % (pid, tid))
    return s.rsplit(")", 1)[1].split() if ")" in s else None  # [0] is the state, field 3 of proc(5)


def thread_counters(pid):
    rows = {}
    for tid in map(int, os.listdir("/proc/%d/task" % pid)):
        f, base = stat_fields(pid, tid), "/proc/%d/task/%d/" % (pid, tid)
        sched, status = text(base + "schedstat").split(), text(base + "status")
        vol, inv = re.search(r"^voluntary_ctxt_switches:\s*(\d+)", status, re.M), re.search(r"nonvoluntary_ctxt_switches:\s*(\d+)", status)
        if f is None or len(sched) != 3 or len(f) < 37 or not vol or not inv:   # the thread ended between two reads
            continue
        rows[tid] = [int(sched[0]), int(sched[1]), int(sched[2]), int(vol.group(1)), int(inv.group(1)), int(f[7]), int(f[9]), int(f[11]), int(f[12]), int(f[36])]
    return rows


COLUMNS = ["run_ns", "delay_ns", "slices", "voluntary", "involuntary", "minor_faults", "major_faults", "user_ticks", "system_ticks", "cpu"]


def node_memory():
    out = {}
    for d in sorted(glob.glob("/sys/devices/system/node/node[0-9]*")):
        m = dict(re.findall(r"(\w+):\s+(\d+) kB", text(d + "/meminfo")))
        out[os.path.basename(d)] = {k: int(m[k]) for k in ("MemFree", "FilePages", "Shmem", "AnonPages") if k in m}
    return out


def numa_pages(pid):
    t0, pages = time.time(), collections.Counter()
    for line in text("/proc/%d/numa_maps" % pid).splitlines():
        kind = "anon" if " anon=" in line and " file=" not in line else "file"
        kb = re.search(r"kernelpagesize_kB=(\d+)", line)
        for node, n in re.findall(r" N(\d+)=(\d+)", line):
            pages["%s N%s" % (kind, node)] += int(n) * (int(kb.group(1)) if kb else 4)
    return {"kB": dict(pages), "read_s": round(time.time() - t0, 3)}


def sample(a):
    t_end = time.time() + 900
    workers = {}
    while len(workers) < a.procs:
        if time.time() > t_end:
            sys.exit("only %d workers found" % len(workers))
        time.sleep(1)
        workers = find_workers(a.threads)
    siblings = {int(re.search(r"cpu(\d+)/", p).group(1)): text(p).strip() for p in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/topology/thread_siblings_list")}
    t0, n = time.time(), 0
    data = {"schema": "geant5-thread-waits/1", "start_unix": t0, "workers": {str(p): t for p, t in workers.items()}, "columns": COLUMNS, "siblings": siblings,
            "counters": [], "reasons": {}, "load": [], "numa": [], "numa_balancing": text("/proc/sys/kernel/numa_balancing").strip()}
    reasons = {p: collections.Counter() for p in workers}
    while True:
        alive = [p for p in workers if os.path.exists("/proc/%d/task" % p)]
        if not alive:
            break
        now = time.time() - t0
        if n % 20 == 0:
            row = {"t": round(now, 2), "threads": {}, "nodes": node_memory(), "vmstat": {k: int(v) for k, v in VMSTAT.findall(text("/proc/vmstat"))}}
            for p in alive:
                try:
                    row["threads"][str(p)] = thread_counters(p)
                except OSError:
                    pass
            data["counters"].append(row)
        if n in (60, 60 + a.full_every) or n % a.full_every == 0 and n:
            data["numa"].append({"t": round(now, 2), "pages": {str(p): numa_pages(p) for p in alive}})
        running = collections.Counter()
        for p in alive:
            try:
                tids = [int(x) for x in os.listdir("/proc/%d/task" % p)]
            except OSError:
                continue
            for tid in tids:
                f = stat_fields(p, tid)
                if f is None:
                    continue
                if f[0] == "R":
                    running[int(f[36])] += 1
                    reasons[p]["R"] += 1
                else:
                    base = "/proc/%d/task/%d/" % (p, tid)
                    call = text(base + "syscall").split()
                    reasons[p]["%s %s call=%s" % (f[0], text(base + "wchan") or "?", call[0] if call else "?")] += 1
        cores = collections.Counter(siblings.get(c, str(c)) for c in running.elements())
        data["load"].append([round(now, 1), sum(running.values()), sum(v - 1 for v in running.values() if v > 1), len(running), len(cores)])
        n += 1
        time.sleep(max(0.0, t0 + n - time.time()))
    data["reasons"] = {str(p): dict(c) for p, c in reasons.items()}
    data["load_columns"] = ["t", "runnable threads", "runnable threads beyond one per hardware thread", "hardware threads in use", "cores in use"]
    with gzip.open(a.out, "wt") as f:
        json.dump(data, f)
    print("sampled %d workers for %.0f s" % (len(workers), time.time() - t0))


def event_wait(path):
    """Seconds without CPU per event, from the wall and CPU time that the plugin stores for every event."""
    ev = json.load(open(path))["events"]
    return sum(e["cycle_wall_s"] - e["cycle_cpu_s"] for e in ev) / len(ev)


def report(a):
    d = json.load(gzip.open(a.out, "rt"))
    pool = {w["tag"]: w for w in json.load(open(a.pool))["workers"]}
    i = {c: k for k, c in enumerate(d["columns"])}
    print("worker  wait  delay  sleep | cpu   per event: vol   invol  minor faults  system s | main reasons of the sleeping threads")
    rows = []
    for pid, tag in sorted(d["workers"].items(), key=lambda x: x[1]):
        w = pool[tag]
        snaps = [c["threads"][pid] for c in d["counters"] if pid in c["threads"]]
        first, last = {}, {}
        for s in snaps:
            for tid, r in s.items():
                first.setdefault(tid, r)
                last[tid] = r
        busy = sorted(last, key=lambda t: -(last[t][i["run_ns"]]))[:w["threads"]]   # the event threads
        n = w["events"]
        tot = {c: sum(last[t][i[c]] - first[t][i[c]] for t in busy) for c in d["columns"][:-1]}
        wait = event_wait(os.path.join(a.events, tag + ".json"))
        delay = tot["delay_ns"] / 1e9 / n
        top = sorted(((v, k) for k, v in d["reasons"][pid].items() if k != "R"), reverse=True)[:3]
        rows.append((wait, delay))
        print("%-6s %5.2f %6.2f %6.2f | %5.1f %16.0f %7.0f %13.0f %9.3f | %s" % (tag, wait, delay, wait - delay, w["loop_cpu_s"] / n, tot["voluntary"] / n, tot["involuntary"] / n,
              tot["minor_faults"] / n, tot["system_ticks"] / 100.0 / n, "; ".join("%s: %d" % (k, v) for v, k in top)))
    print("mean   %5.2f %6.2f   largest wait %.2f, workers above 1 s: %d" % (sum(r[0] for r in rows) / len(rows), sum(r[1] for r in rows) / len(rows),
                                                                        max(r[0] for r in rows), sum(r[0] > 1 for r in rows)))
    mid = [l for l in d["load"] if l[1] >= 0.9 * max(x[1] for x in d["load"])]
    print("load: " + ", ".join("%s %.1f" % (c, sum(l[k] for l in mid) / len(mid)) for k, c in enumerate(d["load_columns"]) if k))
    v0, v1 = d["counters"][0]["vmstat"], d["counters"][-1]["vmstat"]
    print("vmstat, change: " + ", ".join("%s %d" % (k, v1[k] - v0.get(k, 0)) for k in sorted(v1) if v1[k] != v0.get(k, 0)))
    print("least free memory of a domain, GiB: " + " ".join("%s %.1f" % (n, min(c["nodes"][n]["MemFree"] for c in d["counters"]) / 2**20) for n in sorted(d["counters"][0]["nodes"])))
    if d["numa"]:
        share = {}
        for pid, x in d["numa"][-1]["pages"].items():
            an = {k: v for k, v in x["kB"].items() if k.startswith("anon")}
            share[d["workers"][pid]] = "%s %.0f%%" % (max(an, key=an.get)[5:], 100.0 * max(an.values()) / sum(an.values())) if an else "-"
        print("largest share of the anonymous memory in one domain: " + " ".join("%s:%s" % kv for kv in sorted(share.items())))
    print("NUMA balancing of the kernel: " + d["numa_balancing"])


ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
sub = ap.add_subparsers(dest="mode")
p = sub.add_parser("sample")
p.add_argument("out")
p.add_argument("--procs", type=int, default=16)
p.add_argument("--threads", type=int, default=16)
p.add_argument("--full-every", type=int, default=600)
p = sub.add_parser("report")
p.add_argument("out")
p.add_argument("pool")
p.add_argument("events")
a = ap.parse_args()
if a.mode is None:
    ap.error("sample or report")
(sample if a.mode == "sample" else report)(a)
