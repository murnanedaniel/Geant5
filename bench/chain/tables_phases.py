#!/usr/bin/env python3
"""Run the tables stage (convert_reco_tables.py) with a clock around its main functions. The stage code is unchanged.

    tables_phases.py <out.json> convert_reco_tables.py <arguments of the script>

Every function below is timed without the timed functions it calls: wall time, user and system CPU of the process,
CPU of the main thread, page faults, and the bytes of memory the process gained. Wall time minus the CPU of the main
thread is the time in which the main thread didn't run.

Test settings, for measurements only:
  G5_MALLOC=notrim    glibc never gives freed memory back (the stage's own limit is 2 GiB of free memory at the top)
  G5_MALLOC=onearena  the same, and all threads allocate from one heap
  G5_THP=off          no transparent huge pages for this process (prctl PR_SET_THP_DISABLE)
  G5_NUMA=pin         the run stays on the cores of NUMA domain <run> mod 8, so its memory is local
  G5_NUMA=nobalance   memory from the nearest domain with room, under an explicit policy: the kernel doesn't sample or
                      migrate such pages (set_mempolicy MPOL_PREFERRED without a node, "local allocation")
  G5_SPLIT=1          the truth tables are written by a second process of the same run, at the same time
"""
import ctypes
import functools
import json
import os
import resource
import runpy
import sys
import time

T0 = time.time()
out_path, script = sys.argv[1], sys.argv[2]
sys.argv = sys.argv[2:]
sys.path[0] = os.path.dirname(os.path.abspath(script))
PAGE = 4096
phases, stack, peaks = {}, [], {}


def clock():
    p, t = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_THREAD)
    with open("/proc/self/statm") as f:
        rss = int(f.read().split()[1]) * PAGE
    return (time.perf_counter(), p.ru_utime, p.ru_stime, t.ru_utime + t.ru_stime, p.ru_minflt, p.ru_majflt, rss,
            p.ru_nvcsw, p.ru_nivcsw)


FIELDS = ("wall_s", "user_s", "sys_s", "main_cpu_s", "minflt", "majflt", "rss_gain", "switch_wait", "switch_preempt")


def book(name, since, until):
    r = phases.setdefault(name, dict.fromkeys(FIELDS, 0))
    for k, a, b in zip(FIELDS, since, until):
        r[k] += b - a
    peaks[name] = max(peaks.get(name, 0), until[6])


def timed(name, f):
    @functools.wraps(f)
    def g(*a, **k):
        now = clock()
        if stack:
            book(stack[-1][0], stack[-1][1], now)
        stack.append([name, now])
        r = phases.setdefault(name, dict.fromkeys(FIELDS, 0))
        r["calls"] = r.get("calls", 0) + 1
        try:
            return f(*a, **k)
        finally:
            now = clock()
            book(name, stack.pop()[1], now)
            if stack:
                stack[-1][1] = now
    return g


def patch(owner, attr, name):
    setattr(owner, attr, timed(name, getattr(owner, attr)))


def stage():
    import pyarrow as pa
    import pyarrow.parquet as pq
    import uproot
    import convert_calo_digi as ccd
    import convert_particles_full as cpf
    import convert_pfos as cp
    import utils.jagged as jagged
    import utils.particle_id_map as pim
    mode = os.environ.get("G5_MALLOC", "")
    if mode:
        keep = jagged.keep_freed_memory

        def keep_all():
            keep()
            libc = ctypes.CDLL(None)
            ok = [libc.mallopt(-1, -1)]                 # M_TRIM_THRESHOLD, the largest size_t
            if mode == "onearena":
                ok.append(libc.mallopt(-8, 1))          # M_ARENA_MAX
            print("G5_MALLOC=%s mallopt %s" % (mode, ok), flush=True)
        jagged.keep_freed_memory = cpf.keep_freed_memory = keep_all
    patch(uproot.behaviors.TBranch.HasBranches, "arrays", "read ROOT")
    patch(uproot.behaviors.TBranch.TBranch, "array", "read ROOT")
    for m in (jagged, ccd, cp, cpf):
        patch(m, "open_tree", "open ROOT")
    patch(pq, "write_table", "write Parquet")
    patch(pq, "read_table", "read Parquet")
    patch(pa, "concat_tables", "concat tables")
    patch(ccd, "merge_per_particle", "cells: merge contributions")
    patch(ccd, "cells_of", "cells: rest")
    patch(cp, "process_chunk", "clusters and PFOs")
    patch(pim, "match_event", "particle map: match")
    patch(cpf, "acts_columns", "particle map: rest")
    patch(cpf, "linked_interactions", "truth: interactions")
    patch(cpf, "_column", "truth: join columns")
    patch(cpf, "convert_run", "truth: event loop")
    return cpf


def kernel_settings():
    libc = ctypes.CDLL(None, use_errno=True)
    done = []
    if os.environ.get("G5_THP") == "off":
        done.append("thp off rc=%d" % libc.prctl(41, 1, 0, 0, 0))
    numa = os.environ.get("G5_NUMA", "")
    if numa == "pin":
        domain = int(sys.argv[sys.argv.index("--output-subdir") + 1]) % 8
        cpus = open("/sys/devices/system/node/node%d/cpulist" % domain).read().strip().split(",")
        cpus = {c for r in cpus for c in range(int(r.split("-")[0]), int(r.split("-")[-1]) + 1)}
        os.sched_setaffinity(0, cpus)
        done.append("pinned to domain %d, %d hardware threads" % (domain, len(os.sched_getaffinity(0))))
    elif numa == "nobalance":
        rc = libc.syscall(238, 1, None, 0)              # x86-64 set_mempolicy(MPOL_PREFERRED, NULL, 0)
        done.append("local allocation rc=%d errno=%d" % (rc, ctypes.get_errno()))
    if done:
        print("kernel settings: " + ", ".join(done), flush=True)


kernel_settings()
cpf = stage()
t_import = time.time() - T0
second = None
if os.environ.get("G5_SPLIT"):
    import yaml
    i = sys.argv.index("--config") + 1
    cfg = yaml.safe_load(open(sys.argv[i]))
    truth = cfg.pop("truth_tables")
    run = sys.argv[sys.argv.index("--output-subdir") + 1]
    runs = sys.argv[sys.argv.index("--output") + 1]
    mine = "%s.reco.yaml" % out_path
    yaml.safe_dump(cfg, open(mine, "w"))
    sys.argv[i] = mine
    second = os.fork()
    if second == 0:
        out_path += ".truth.json"
        sys.argv = ["convert_particles_full.py", "--output", runs, "--output-subdir", run, "--events", "-1",
                    "--sim-input-name", cfg["sim_input_name"], "--native-particles", truth["native_particles"],
                    "--generator-particles", truth["generator_particles"]]

start = clock()
stack.append(["rest", start])
rc = 1
try:
    if second == 0:
        rc = cpf.main()
    else:
        runpy.run_path(script, run_name="__main__")
        rc = 0
except SystemExit as e:
    rc = e.code or 0
end = clock()
book(stack[0][0], stack[0][1], end)
if second:
    child = os.waitstatus_to_exitcode(os.waitpid(second, 0)[1])
    rc = rc or child
json.dump({"rc": rc, "import_s": t_import, "start": T0, "end": time.time(), "phases": phases, "peak_rss": peaks,
           "maxrss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
           "total": dict(zip(FIELDS, (b - a for a, b in zip(start, end))))}, open(out_path, "w"), indent=1)
sys.exit(rc)
