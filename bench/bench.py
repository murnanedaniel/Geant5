#!/usr/bin/env python3
"""Geant5 benchmark suite: one command per measurement, one JSON file per result.

Run inside the pinned image, from a directory that can hold the outputs:

  stack/run_in_image.sh python3 bench/bench.py <measurement> --input golden.hepmc3 --result out.json

Measurements:
  throughput        full-node events per node-hour for a process x thread layout
  single-thread     CPU seconds per event for one process with one thread
  memory            peak resident memory per worker and per node, with a time series
  costmap           steps and time by subdetector, particle type and physics process
  thread-scaling    one process, 1 to 256 threads
  packing           full node, process x thread layouts
  single-particle   particle gun battery, with the step profiler
  geantino          geometry-only navigation with geantinos and charged geantinos
  reproducibility   repeat runs with fixed seeds and compare them bit by bit

Every result records the Slurm job id, the git commit, the image digest and the host.
Output sizes, the bit-identity comparison and the equivalence report are separate tools:
bench/output_size.py, bench/gate/bitwise.py, bench/gate/equivalence.py.
"""
import argparse
import glob
import ctypes
import datetime
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STEERING = os.path.join(REPO, "stack", "ddsim_golden.py")
STEERING_EXTRA = []  # --kill-calo and other options passed to every worker
PRODUCTION_EVENTS_PER_RUN = 1280  # events per ddsim process in ColliderML production


# ----------------------------------------------------------------------------- metadata

def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def count_hepmc_events(path):
    n = 0
    with open(path, "rb") as f:
        for line in f:
            if line.startswith(b"E "):
                n += 1
    return n


def cpu_info():
    model = ""
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    mem_kb = 0
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemTotal:"):
                mem_kb = int(line.split()[1])
    return {"model": model, "logical_cpus": os.cpu_count(), "usable_cpus": len(os.sched_getaffinity(0)),
            "mem_total_gb": round(mem_kb / 1048576.0, 1)}


def metadata(measurement, args):
    m = {
        "schema": "geant5-bench/1",
        "measurement": measurement,
        "date_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "git_commit": os.environ.get("G5_GIT_COMMIT"),
        "image": os.environ.get("G5_IMAGE"),
        "image_digest": os.environ.get("G5_IMAGE_DIGEST"),
        "host": os.environ.get("G5_HOST") or os.uname().nodename,
        "cpu": cpu_info(),
        "command": " ".join(sys.argv),
        "overrides": {k: os.environ[k] for k in ("G5_G4_PREFIX", "G5_DD4HEP_PREFIX", "G5_ODD_COMPACT")
                      if os.environ.get(k)},
        "label": getattr(args, "label", None),
        "steering_extra": list(STEERING_EXTRA),
    }
    inp = getattr(args, "input", None)
    if inp:
        m["input"] = {"path": os.path.abspath(inp), "sha256": sha256_of(inp), "events": count_hepmc_events(inp)}
    return m


def write_result(args, result):
    path = os.path.abspath(args.result)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(result, f, indent=1)
    os.replace(path + ".tmp", path)
    print("wrote", path, flush=True)


# ----------------------------------------------------------------------------- CPU layout

def cpu_topology():
    """Return the list of physical cores, each a sorted list of its logical CPUs."""
    usable = os.sched_getaffinity(0)
    cores = {}
    for cpu in sorted(usable):
        try:
            with open("/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list" % cpu) as f:
                sib = f.read().strip()
        except OSError:
            sib = str(cpu)
        members = []
        for part in sib.split(","):
            if "-" in part:
                lo, hi = part.split("-")
                members += list(range(int(lo), int(hi) + 1))
            else:
                members.append(int(part))
        members = tuple(c for c in sorted(members) if c in usable)
        cores[members[0]] = list(members)
    return [cores[k] for k in sorted(cores)]


CORE_OFFSET = 0  # --core-offset: leave the first cores to another measurement on the same node
PIN_HELP = "auto: each process on its own cores if the pool uses every hardware thread, else left to the kernel"
CORE_LIST = None  # --core-list: the physical cores to pin to, in order, instead of a contiguous block


def pin_sets(n_procs, threads, policy):
    """CPU sets per worker. 'none' leaves scheduling to the kernel.
    'compact' gives each worker its own block of cores: one logical CPU per thread while the
    layout fits on physical cores, both hardware threads of each core once it does not."""
    if policy == "none":
        return [None] * n_procs
    # 'compact-mem' has the CPU sets of 'compact'; the memory is bound in run_pool.
    cores = cpu_topology()
    cores = [cores[i] for i in CORE_LIST] if CORE_LIST else cores[CORE_OFFSET:]
    total = n_procs * threads
    sets = []
    if total <= len(cores):
        for w in range(n_procs):
            sets.append({cores[c][0] for c in range(w * threads, (w + 1) * threads)})
    else:
        per = max(1, len(cores) // n_procs)
        for w in range(n_procs):
            s = set()
            for c in range(w * per, min((w + 1) * per, len(cores))):
                s.update(cores[c])
            sets.append(s or None)
    return sets


def resolve_pin(n_procs, threads, policy):
    """'auto' is 'compact' for a pool of several processes that uses every hardware thread of the node, with whole cores
    per process, and 'none' for any other pool: smaller pools may share the node with another one. Other policies stay.
    If this process may not use every CPU of the node, 'auto' is 'none'. Pools that run at the same time need --pin none."""
    if policy != "auto":
        return policy
    cores = cpu_topology()
    total = sum(len(c) for c in cores)
    if n_procs < 2 or n_procs * threads != total or total != os.cpu_count() or len({len(c) for c in cores}) != 1 or CORE_LIST or CORE_OFFSET:
        return "none"
    return "compact" if all(s and len(s) == threads for s in pin_sets(n_procs, threads, "compact")) else "none"


def numa_node(cpus):
    """The one NUMA domain that has all the CPUs. An error if they are in several."""
    nodes = {int(d[4:]) for c in cpus for d in os.listdir("/sys/devices/system/cpu/cpu%d" % c) if d.startswith("node") and d[4:].isdigit()}
    if len(nodes) != 1:
        raise SystemExit("--pin compact-mem: the CPUs of one worker are in NUMA domains %s" % sorted(nodes))
    if max(nodes) > 63 or os.uname().machine != "x86_64":   # bind_memory: one 64-bit mask, system call number of x86-64
        raise SystemExit("--pin compact-mem needs x86-64 and a NUMA domain below 64")
    return nodes.pop()


def bind_memory(node):
    """Memory of this process only from one NUMA domain: set_mempolicy(MPOL_BIND), x86-64. Kept through exec."""
    libc = ctypes.CDLL(None, use_errno=True)
    mask = ctypes.c_ulong(1 << node)
    if libc.syscall(238, 2, ctypes.byref(mask), 65) != 0:
        raise OSError(ctypes.get_errno(), "set_mempolicy")


# ----------------------------------------------------------------------------- worker pool

class Monitor(threading.Thread):
    """Samples resident memory of the workers and of the node once per second."""

    def __init__(self, pids, keep_series=False, period=1.0):
        super().__init__(daemon=True)
        self.pids = dict(pids)  # tag -> pid
        self.period = period
        self.keep_series = keep_series
        self.stop_flag = threading.Event()
        self.peak_sum_rss_kb = 0
        self.peak_node_used_kb = 0
        self.base_node_used_kb = self.node_used_kb()
        self.series = []
        self.t0 = time.monotonic()

    @staticmethod
    def node_used_kb():
        total = avail = 0
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail = int(line.split()[1])
        return total - avail

    @staticmethod
    def rss_kb(pid):
        try:
            with open("/proc/%d/status" % pid) as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1])
        except OSError:
            pass
        return 0

    def run(self):
        while not self.stop_flag.is_set():
            rss = [self.rss_kb(p) for p in self.pids.values()]
            s = sum(rss)
            used = self.node_used_kb()
            self.peak_sum_rss_kb = max(self.peak_sum_rss_kb, s)
            self.peak_node_used_kb = max(self.peak_node_used_kb, used)
            if self.keep_series:
                self.series.append([round(time.monotonic() - self.t0, 1), s, used, max(rss) if rss else 0])
            self.stop_flag.wait(self.period)


def worker_command(spec, out_dir):
    wdir = os.path.join(out_dir, spec["tag"])
    os.makedirs(wdir, exist_ok=True)
    cmd = [sys.executable, STEERING, "--output", os.path.join(wdir, "edm4hep.root"),
           "--events", str(spec["events"]), "--threads", str(spec["threads"]), "--seed", str(spec["seed"]),
           "--bench-json", os.path.join(wdir, "bench.json")]
    if spec.get("gun"):
        cmd += ["--gun", spec["gun"], "--gun-energy", str(spec.get("gun_energy", 10.0)),
                "--gun-multiplicity", str(spec.get("gun_multiplicity", 1))]
    else:
        cmd += ["--input", spec["input"], "--skip", str(spec.get("skip", 0))]
    if spec.get("profile"):
        cmd.append("--profile-steps")
    cmd += spec.get("extra", [])
    cmd += STEERING_EXTRA
    return wdir, cmd


def slice_inputs(specs, out_dir):
    """Give every worker that does not start at the first input event its own input file.

    ddsim can skip input events (--skipNEvents), but on the golden file the stock image
    then stops with "GenRunInfo::set_weight_names: Duplicate weight name". So the events of
    each worker are cut into a file of their own, in one pass over the source, and the
    worker reads that file from its start. The cut is plain text and keeps the header.
    """
    todo = [s for s in specs if s.get("input") and s.get("skip", 0) > 0]
    if not todo:
        return
    by_source = {}
    for s in todo:
        by_source.setdefault(s["input"], []).append(s)
    end = "HepMC::Asciiv3-END_EVENT_LISTING\n"
    for source, group in by_source.items():
        outs = []
        for s in group:
            wdir = os.path.join(out_dir, s["tag"])
            os.makedirs(wdir, exist_ok=True)
            path = os.path.join(wdir, "input.hepmc3")
            outs.append((s["skip"], s["skip"] + s["events"], open(path, "w"), s, path))
        header = []
        index = -1
        last = max(o[1] for o in outs)
        with open(source) as src:
            active = []
            for line in src:
                if line.startswith("E "):
                    if index < 0:
                        for o in outs:
                            o[2].writelines(header)
                    index += 1
                    if index >= last:
                        break
                    active = [o[2] for o in outs if o[0] <= index < o[1]]
                elif line.startswith("HepMC::Asciiv3-END"):
                    break
                if index < 0:
                    header.append(line)
                else:
                    for f in active:
                        f.write(line)
        for lo, hi, f, s, path in outs:
            f.write(end)
            f.close()
            s["first_event"] = s["skip"]
            s["source_input"] = s["input"]
            s["input"] = path
            s["skip"] = 0


def output_files(wdir):
    """The EDM4hep files of a worker: edm4hep.root, or its closed chunks edm4hep.chunkNNNN.root (--events-per-file)."""
    one = os.path.join(wdir, "edm4hep.root")
    return ([one] if os.path.exists(one) else []) + sorted(glob.glob(os.path.join(wdir, "edm4hep.chunk[0-9][0-9][0-9][0-9].root")))


def run_pool(specs, out_dir, keep_output=False, keep_series=False, log=print):
    """Start all workers at once, wait for all, return per-worker and pool figures."""
    os.makedirs(out_dir, exist_ok=True)
    slice_inputs(specs, out_dir)
    procs = {}
    t_start = time.monotonic()
    for spec in specs:
        wdir, cmd = worker_command(spec, out_dir)
        cpus = spec.get("cpus")
        logf = open(os.path.join(wdir, "log.txt"), "w")

        def pre(cpus=cpus, node=spec.get("mem_node")):
            if cpus:
                os.sched_setaffinity(0, cpus)
            if node is not None:
                bind_memory(node)
        env = None
        n_gpu = int(os.environ.get("G5_WORKER_GPUS", "0"))
        if n_gpu > 0:
            # GPU offload runs: worker i uses device i modulo the number of devices.
            # The devices come from the inherited list, if the scheduler set one.
            have = [d for d in os.environ.get("CUDA_VISIBLE_DEVICES", "").split(",") if d] \
                or [str(i) for i in range(n_gpu)]
            if len(have) < n_gpu:
                raise SystemExit("G5_WORKER_GPUS=%d but CUDA_VISIBLE_DEVICES lists %d" % (n_gpu, len(have)))
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=have[len(procs) % n_gpu])
        p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, preexec_fn=pre, cwd=wdir, env=env)
        procs[spec["tag"]] = {"spec": spec, "pid": p.pid, "popen": p, "log": logf, "wdir": wdir,
                              "start": time.monotonic(), "cmd": cmd}
    mon = Monitor({t: w["pid"] for t, w in procs.items()}, keep_series=keep_series)
    mon.start()
    pending = set(procs)
    while pending:
        for tag in list(pending):
            w = procs[tag]
            pid, status, ru = os.wait4(w["pid"], os.WNOHANG)
            if pid == 0:
                continue
            w["end"] = time.monotonic()
            w["rc"] = os.waitstatus_to_exitcode(status)
            w["ru"] = ru
            w["popen"].returncode = w["rc"]
            pending.discard(tag)
        time.sleep(0.2)
    t_end = time.monotonic()
    mon.stop_flag.set()
    mon.join()

    workers = []
    for tag, w in procs.items():
        w["log"].close()
        spec = w["spec"]
        res = {"tag": tag, "rc": w["rc"], "events": spec["events"], "threads": spec["threads"],
               "seed": spec["seed"], "first_event": spec.get("first_event", spec.get("skip", 0)),
               "cpus": sorted(spec["cpus"]) if spec.get("cpus") else None, "mem_node": spec.get("mem_node"),
               "wall_s": round(w["end"] - w["start"], 3),
               "user_cpu_s": round(w["ru"].ru_utime, 3), "sys_cpu_s": round(w["ru"].ru_stime, 3),
               "peak_rss_mb": round(w["ru"].ru_maxrss / 1024.0, 1),
               "profile": bool(spec.get("profile"))}
        roots = output_files(w["wdir"])
        res["output_bytes"] = sum(os.path.getsize(r) for r in roots)
        res["output_files"] = len(roots)
        bj = os.path.join(w["wdir"], "bench.json")
        if os.path.exists(bj):
            with open(bj) as f:
                b = json.load(f)
            res["events_done"] = b["n_events"]
            res["loop_wall_s"] = b["event_loop_wall_s"]
            res["loop_cpu_s"] = b["event_loop_process_cpu_s"]
            res["init_and_exit_wall_s"] = round(res["wall_s"] - b["event_loop_wall_s"], 3)
            if b.get("first_begin_monotonic_s") and b.get("last_end_monotonic_s"):
                # The plugin and this script read the same clock. Start-up runs to the first event, exit from the last one.
                res["startup_wall_s"] = round(b["first_begin_monotonic_s"] - w["start"], 3)
                res["exit_wall_s"] = round(w["end"] - b["last_end_monotonic_s"], 3)
            res["event_cpu_s_sum"] = round(sum(e["cpu_s"] for e in b["events"]), 3)
            res["event_cycle_cpu_s_sum"] = round(sum(e["cycle_cpu_s"] for e in b["events"]), 3)
            res["plugin_json"] = bj
            # Long-run rate of this worker: threads x events / thread time, over the events
            # that are not the first of their thread. A thread's cycle time runs from the end
            # of its previous event to the end of this one, so it includes input, output and
            # any waiting, but not the idle tail at the end of a short run.
            later = [e["cycle_wall_s"] for e in b["events"] if e["cycle_wall_s"] != e["wall_s"]]
            if later:
                res["long_run_events_per_s"] = round(spec["threads"] * len(later) / sum(later), 6)
                res["events_in_long_run_estimate"] = len(later)
        else:
            res["events_done"] = 0
        res["ok"] = (res["rc"] == 0 and res["events_done"] == spec["events"])
        if not keep_output:
            for r in roots:
                os.remove(r)
        sliced = os.path.join(w["wdir"], "input.hepmc3")
        if os.path.exists(sliced):
            os.remove(sliced)
        workers.append(res)
        if not res["ok"]:
            log("worker %s failed: rc=%s events_done=%s, see %s" % (tag, res["rc"], res["events_done"],
                                                                  os.path.join(w["wdir"], "log.txt")))

    ok = [w for w in workers if w["ok"]]
    total_events = sum(w["events"] for w in ok)
    outer = t_end - t_start
    pool = {
        "all_ok": len(ok) == len(workers),
        "n_workers": len(workers),
        "total_events": total_events,
        "outer_wall_s": round(outer, 3),
        "peak_sum_worker_rss_gb": round(mon.peak_sum_rss_kb / 1048576.0, 2),
        "peak_node_used_gb": round(mon.peak_node_used_kb / 1048576.0, 2),
        "node_used_before_gb": round(mon.base_node_used_kb / 1048576.0, 2),
        "max_worker_peak_rss_mb": max([w["peak_rss_mb"] for w in workers] or [0]),
        "mean_worker_peak_rss_mb": round(sum(w["peak_rss_mb"] for w in workers) / max(1, len(workers)), 1),
    }
    if ok and total_events:
        # Outer: everything, including start-up, as run here.
        pool["events_per_node_hour_outer"] = round(total_events / outer * 3600.0, 1)
        # Steady: rate of the event loops, all workers running side by side.
        rate = sum(w["events"] / w["loop_wall_s"] for w in ok)
        pool["events_per_node_hour_steady"] = round(rate * 3600.0, 1)
        pool["node_ms_per_event_steady"] = round(1000.0 / rate, 2)
        if all("long_run_events_per_s" in w for w in ok):
            # Steady rate without the end-of-run tail (see the worker field above).
            pool["events_per_node_hour_long_run"] = round(3600.0 * sum(w["long_run_events_per_s"] for w in ok), 1)
        init = sum(w["init_and_exit_wall_s"] for w in ok) / len(ok)
        pool["mean_init_and_exit_wall_s"] = round(init, 2)
        # Projection to the production run length: one start-up per PRODUCTION_EVENTS_PER_RUN events.
        per_proc_rate = rate / len(ok)
        t_run = init + PRODUCTION_EVENTS_PER_RUN / per_proc_rate
        pool["events_per_node_hour_at_production_run_length"] = round(len(ok) * PRODUCTION_EVENTS_PER_RUN / t_run * 3600.0, 1)
        pool["cpu_s_per_event_total"] = round(sum(w["user_cpu_s"] + w["sys_cpu_s"] for w in ok) / total_events, 3)
        pool["cpu_s_per_event_loop"] = round(sum(w["loop_cpu_s"] for w in ok) / total_events, 3)
        pool["cpu_s_per_event_in_event_action"] = round(sum(w["event_cpu_s_sum"] for w in ok) / total_events, 3)
        pool["output_mb_per_event"] = round(sum(w["output_bytes"] for w in ok) / total_events / 1e6, 3)
    if keep_series:
        pool["rss_series_columns"] = ["t_s", "sum_worker_rss_kb", "node_used_kb", "max_worker_rss_kb"]
        pool["rss_series"] = mon.series
    return {"pool": pool, "workers": workers}


def layout_specs(args, n_procs, threads, events_per_proc, pin, seed=None, profile=False, first_event=0,
                 same_events=False, tag_prefix="w", rotate=0, same_seed=False):
    sets = pin_sets(n_procs, threads, pin)
    specs = []
    for w in range(n_procs):
        specs.append({
            "tag": "%s%03d" % (tag_prefix, w),
            "input": os.path.abspath(args.input),
            "events": events_per_proc,
            # With same_events and rotate N, worker w starts at first + (w x events) mod N, so that
            # layouts with fewer events per process still cover the same N events equally often.
            "skip": ((first_event + (w * events_per_proc) % rotate if rotate else first_event) if same_events
                     else first_event + w * events_per_proc),
            "threads": threads,
            # Worker w runs with seed + w. Geant4 numbers the events of every process from
            # zero. If the event seed follows from the run seed and that number, one seed
            # for all workers would give them the same random streams.
            # same_seed: every worker gets the base seed. With the per-event seeding patch the
            # stream of an event then depends only on its index in the input file of its process.
            # Pools that cut the input differently share only the events with the same index in both
            # cuts (bench/gate/by_event_number.py --events-per-file).
            "seed": (args.seed if seed is None else seed) + (0 if same_seed else w),
            "cpus": sets[w], "mem_node": numa_node(sets[w]) if pin == "compact-mem" else None,
            "profile": profile,
        })
    return specs


def check_events(args, need):
    have = count_hepmc_events(args.input)
    if need > have:
        raise SystemExit("layout needs %d input events, %s has %d" % (need, args.input, have))


# ----------------------------------------------------------------------------- measurements

def cmd_throughput(args, measurement="throughput", keep_series=False):
    same = getattr(args, "same_events", False)
    first = getattr(args, "first_event", 0)
    rotate = getattr(args, "rotate_events", 0) or 0
    if rotate and (rotate < 0 or args.events_per_proc < 1 or not same or rotate % args.events_per_proc
                   or (args.procs * args.events_per_proc) % rotate):
        raise SystemExit("--rotate-events N needs --same-events, N a positive multiple of --events-per-proc, and "
                         "processes x events per process a multiple of N")
    check_events(args, first + (max(rotate, args.events_per_proc) if same else args.procs * args.events_per_proc))
    res = metadata(measurement, args)
    pin = resolve_pin(args.procs, args.threads, args.pin)
    res["layout"] = {"procs": args.procs, "threads": args.threads, "events_per_proc": args.events_per_proc,
                     "pin": pin, "seed": args.seed, "same_events": same, "first_event": first,
                     "rotate_events": rotate, "same_seed": bool(getattr(args, "same_seed", False))}
    specs = layout_specs(args, args.procs, args.threads, args.events_per_proc, pin, first_event=first,
                         same_events=getattr(args, "same_events", False), rotate=rotate,
                         same_seed=getattr(args, "same_seed", False))
    out = run_pool(specs, args.out_dir, keep_output=args.keep_output, keep_series=keep_series)
    res.update(out)
    write_result(args, res)
    p = res["pool"]
    print("throughput %dx%d: %s events/node-hour steady, %s outer, peak node %s GB, worker peak %s MB"
          % (args.procs, args.threads, p.get("events_per_node_hour_steady"), p.get("events_per_node_hour_outer"),
             p["peak_sum_worker_rss_gb"], p["max_worker_peak_rss_mb"]))
    return 0 if p["all_ok"] else 1


def cmd_memory(args):
    return cmd_throughput(args, measurement="memory", keep_series=True)


def cmd_single_thread(args):
    check_events(args, args.events)
    res = metadata("single-thread", args)
    cores = cpu_topology()
    cpu = cores[(args.core + CORE_OFFSET) % len(cores)][0]
    spec = {"tag": "t1", "input": os.path.abspath(args.input), "events": args.events, "skip": args.first_event,
            "threads": 1, "seed": args.seed, "cpus": {cpu}}
    res["layout"] = {"procs": 1, "threads": 1, "events": args.events, "pinned_cpu": cpu, "seed": args.seed}
    out = run_pool([spec], args.out_dir, keep_output=args.keep_output)
    res.update(out)
    w = out["workers"][0]
    if w["ok"]:
        with open(w["plugin_json"]) as f:
            ev = json.load(f)["events"]
        res["per_event"] = [{k: e[k] for k in ("event", "primaries", "cpu_s", "wall_s", "cycle_cpu_s", "rss_kb")}
                            for e in ev]
        res["cpu_s_per_event"] = round(w["loop_cpu_s"] / w["events"], 3)
        res["cpu_s_per_event_median"] = sorted(e["cycle_cpu_s"] for e in ev)[len(ev) // 2]
        print("single thread: %.3f CPU-s per event over %d events, peak RSS %.0f MB"
              % (res["cpu_s_per_event"], w["events"], w["peak_rss_mb"]))
    write_result(args, res)
    return 0 if w["ok"] else 1


def cmd_costmap(args):
    """Step profile on --procs single-thread workers over disjoint events, plus the same events
    without the stepping action to measure what the profiler costs."""
    import costmap as cm
    check_events(args, args.procs * args.events_per_proc)
    res = metadata("costmap", args)
    res["layout"] = {"procs": args.procs, "threads": 1, "events_per_proc": args.events_per_proc, "pin": "compact",
                     "seed": args.seed}
    n = args.procs
    sets = pin_sets(2 * n, 1, "compact")
    prof = layout_specs(args, n, 1, args.events_per_proc, "none", profile=True, tag_prefix="prof")
    plain = layout_specs(args, n, 1, args.events_per_proc, "none", profile=False, tag_prefix="plain")
    for i, s in enumerate(prof):
        s["cpus"] = sets[i]
    for i, s in enumerate(plain):
        s["cpus"] = sets[n + i]
    out = run_pool(prof + plain, args.out_dir, keep_output=args.keep_output)
    wp = [w for w in out["workers"] if w["profile"] and w["ok"]]
    wn = [w for w in out["workers"] if not w["profile"] and w["ok"]]
    res["workers"] = out["workers"]
    res["pool"] = out["pool"]
    if wp:
        res["costmap"] = cm.aggregate([w["plugin_json"] for w in wp])
        if wn:
            c_prof = sum(w["event_cpu_s_sum"] for w in wp)
            c_plain = sum(w["event_cpu_s_sum"] for w in wn)
            res["profiler_overhead"] = {"cpu_s_with_profiler": round(c_prof, 2), "cpu_s_without": round(c_plain, 2),
                                        "ratio": round(c_prof / c_plain, 4) if c_plain else None}
            res["costmap"]["events_plain"] = cm.event_table([w["plugin_json"] for w in wn])
    write_result(args, res)
    ok = len(wp) == n and len(wn) == n
    if wp:
        cm.print_summary(res["costmap"])
    return 0 if ok else 1


def cmd_thread_scaling(args):
    res = metadata("thread-scaling", args)
    have = count_hepmc_events(args.input)
    points = []
    for t in args.threads:
        n_ev = max(args.min_events, min(args.events_per_thread * t, have))
        specs = layout_specs(args, 1, t, n_ev, args.pin, tag_prefix="T%03d_" % t)
        out = run_pool(specs, args.out_dir, keep_output=False)
        w = out["workers"][0]
        pt = {"threads": t, "events": n_ev, "ok": w["ok"], "pool": out["pool"], "worker": w}
        if w["ok"]:
            with open(w["plugin_json"]) as f:
                ev = json.load(f)["events"]
            cpu = sum(e["cpu_s"] for e in ev)
            pt["events_per_hour_loop"] = round(n_ev / w["loop_wall_s"] * 3600.0, 1)
            pt["thread_cpu_s_per_event"] = round(cpu / n_ev, 3)
            pt["utilisation"] = round(cpu / (t * w["loop_wall_s"]), 4)
            pt["per_event_cpu_s"] = {str(e["event"]): round(e["cpu_s"], 3) for e in ev}
            pt["peak_rss_mb"] = w["peak_rss_mb"]
            print("T=%d: %d events, %.1f events/hour, %.2f CPU-s/event, utilisation %.2f, peak RSS %.0f MB"
                  % (t, n_ev, pt["events_per_hour_loop"], pt["thread_cpu_s_per_event"], pt["utilisation"],
                     w["peak_rss_mb"]), flush=True)
        points.append(pt)
        res["points"] = points
        write_result(args, res)
    return 0 if all(p["ok"] for p in points) else 1


def cmd_packing(args):
    res = metadata("packing", args)
    points = []
    for lay in args.layouts:
        p, t = (int(x) for x in lay.lower().split("x"))
        per = args.total_events // p
        check_events(args, p * per)
        pin = resolve_pin(p, t, args.pin)
        specs = layout_specs(args, p, t, per, pin, tag_prefix="P%03dT%03d_" % (p, t))
        out = run_pool(specs, args.out_dir, keep_output=False)
        pt = {"procs": p, "threads": t, "events_per_proc": per, "pin": pin, "pool": out["pool"],
              "workers": out["workers"]}
        points.append(pt)
        res["points"] = points
        write_result(args, res)
        pp = out["pool"]
        print("%dx%d: %s events/node-hour steady, %s outer, node peak %s GB, ok=%s"
              % (p, t, pp.get("events_per_node_hour_steady"), pp.get("events_per_node_hour_outer"),
                 pp["peak_sum_worker_rss_gb"], pp["all_ok"]), flush=True)
    return 0 if all(p["pool"]["all_ok"] for p in points) else 1


def cmd_single_particle(args):
    import costmap as cm
    res = metadata("single-particle", args)
    specs = []
    sets = pin_sets(len(args.particles) * len(args.energies), 1, "compact")
    i = 0
    for part in args.particles:
        for e in args.energies:
            n = max(args.min_events, int(round(args.gev_budget / e)))
            specs.append({"tag": "%s_%gGeV" % (part.replace("+", "p").replace("-", "m"), e), "gun": part,
                          "gun_energy": e, "events": n, "threads": 1, "seed": args.seed, "cpus": sets[i],
                          "profile": not args.no_profile})
            i += 1
    out = run_pool(specs, args.out_dir, keep_output=False)
    points = []
    for w, s in zip(out["workers"], specs):
        pt = {"particle": s["gun"], "energy_gev": s["gun_energy"], "events": s["events"], "ok": w["ok"], "worker": w}
        if w["ok"]:
            pt["cpu_s_per_event"] = round(w["event_cpu_s_sum"] / s["events"], 5)
            pt["cpu_s_per_gev"] = round(w["event_cpu_s_sum"] / s["events"] / s["gun_energy"], 5)
            pt["peak_rss_mb"] = w["peak_rss_mb"]
            with open(w["plugin_json"]) as f:
                ev = json.load(f)["events"]
            if ev:
                # Resident memory after the first event and at the end: the growth is what
                # the showers add on top of geometry and physics tables.
                pt["hwm_after_first_event_mb"] = round(ev[0]["hwm_kb"] / 1024.0, 1)
                pt["hwm_at_end_mb"] = round(max(e["hwm_kb"] for e in ev) / 1024.0, 1)
            if args.no_profile:
                points.append(pt)
                continue
            agg = cm.aggregate([w["plugin_json"]])
            pt["steps_per_event"] = round(agg["totals"]["steps"] / s["events"], 1)
            pt["tracks_per_event"] = round(agg["totals"]["tracks"] / s["events"], 1)
            pt["by_subdetector"] = agg["by_subdetector"]
            pt["by_particle"] = agg["by_particle"][:8]
            pt["by_process"] = agg["by_process"][:8]
        points.append(pt)
    res["points"] = points
    res["pool"] = out["pool"]
    res["note"] = ("no step profiler: times are stock" if args.no_profile else
                   "times include the step profiler; divide by the costmap profiler_overhead ratio for stock cost")
    write_result(args, res)
    for pt in points:
        if pt["ok"]:
            print("%-8s %6g GeV: %.4f CPU-s/event, %.5f CPU-s/GeV, %s steps/event"
                  % (pt["particle"], pt["energy_gev"], pt["cpu_s_per_event"], pt["cpu_s_per_gev"],
                     pt.get("steps_per_event", "-")))
    return 0 if out["pool"]["all_ok"] else 1


def cmd_geantino(args):
    import costmap as cm
    res = metadata("geantino", args)
    specs = []
    sets = pin_sets(4, 1, "compact")
    i = 0
    for part in ("geantino", "chargedgeantino"):
        for profile in (False, True):
            specs.append({"tag": "%s_%s" % (part, "prof" if profile else "plain"), "gun": part, "gun_energy": args.energy,
                          "gun_multiplicity": args.multiplicity, "events": args.events, "threads": 1,
                          "seed": args.seed, "cpus": sets[i], "profile": profile})
            i += 1
    out = run_pool(specs, args.out_dir, keep_output=False)
    points = {}
    for w, s in zip(out["workers"], specs):
        pt = points.setdefault(s["gun"], {"particles": args.events * args.multiplicity})
        if not w["ok"]:
            pt["ok"] = False
            continue
        if s["profile"]:
            agg = cm.aggregate([w["plugin_json"]])
            pt["steps_per_particle"] = round(agg["totals"]["steps"] / pt["particles"], 2)
            pt["by_subdetector"] = agg["by_subdetector"]
            pt["profiled_cpu_us_per_particle"] = round(1e6 * w["event_cpu_s_sum"] / pt["particles"], 2)
        else:
            pt["cpu_us_per_particle"] = round(1e6 * w["event_cpu_s_sum"] / pt["particles"], 2)
    for name, pt in points.items():
        if "steps_per_particle" in pt and "cpu_us_per_particle" in pt:
            pt["cpu_ns_per_step"] = round(1e3 * pt["cpu_us_per_particle"] / pt["steps_per_particle"], 1)
            print("%s: %.1f steps and %.2f CPU-us per particle, %.0f ns per step"
                  % (name, pt["steps_per_particle"], pt["cpu_us_per_particle"], pt["cpu_ns_per_step"]))
    res["points"] = points
    res["workers"] = out["workers"]
    res["layout"] = {"energy_gev": args.energy, "eta": [-3, 3], "multiplicity": args.multiplicity, "events": args.events}
    write_result(args, res)
    return 0 if out["pool"]["all_ok"] else 1


def cmd_reproducibility(args):
    """Runs: A and B with T=1, C and D with T=--threads, all on the same events and seed.
    Compares A-B (serial repeat), C-D (threaded repeat) and A-C (serial against threaded)."""
    sys.path.insert(0, os.path.join(HERE, "gate"))
    import bitwise
    check_events(args, args.events)
    res = metadata("reproducibility", args)
    t = args.threads
    sets = pin_sets(2 + 2 * t, 1, "compact")
    flat = [next(iter(s)) for s in sets]
    specs = []
    for tag, thr, cpus in (("A_T1", 1, {flat[0]}), ("B_T1", 1, {flat[1]}),
                           ("C_T%d" % t, t, set(flat[2:2 + t])), ("D_T%d" % t, t, set(flat[2 + t:2 + 2 * t]))):
        specs.append({"tag": tag, "input": os.path.abspath(args.input), "events": args.events,
                      "skip": args.first_event, "threads": thr, "seed": args.seed, "cpus": cpus})
    out = run_pool(specs, args.out_dir, keep_output=True)
    res["workers"] = out["workers"]
    res["layout"] = {"events": args.events, "threads": t, "seed": args.seed}
    comps = {}
    if out["pool"]["all_ok"]:
        fps = {}
        for s in specs:
            root = os.path.join(args.out_dir, s["tag"], "edm4hep.root")
            fps[s["tag"]] = bitwise.fingerprint(root)
            with open(os.path.join(args.out_dir, s["tag"], "fingerprint.json"), "w") as f:
                json.dump(fps[s["tag"]], f)
        for name, a, b in (("serial_repeat", "A_T1", "B_T1"), ("threaded_repeat", "C_T%d" % t, "D_T%d" % t),
                           ("serial_vs_threaded", "A_T1", "C_T%d" % t)):
            comps[name] = bitwise.compare(fps[a], fps[b])
            comps[name]["runs"] = [a, b]
            print("%s (%s vs %s): identical=%s, events differing %d of %d"
                  % (name, a, b, comps[name]["identical"], comps[name]["events_differing"],
                     comps[name]["events_compared"]))
    res["comparisons"] = comps
    if not args.keep_output:
        for s in specs:
            root = os.path.join(args.out_dir, s["tag"], "edm4hep.root")
            if os.path.exists(root):
                os.remove(root)
    write_result(args, res)
    return 0 if out["pool"]["all_ok"] else 1


# ----------------------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, need_input=True):
        if need_input:
            p.add_argument("--input", required=True, help="golden HepMC3 input")
        p.add_argument("--result", required=True, help="result JSON to write")
        p.add_argument("--out-dir", default=None, help="scratch directory for worker outputs")
        p.add_argument("--seed", type=int, default=1001)
        p.add_argument("--label", default=None, help="free text stored in the result")
        p.add_argument("--keep-output", action="store_true", help="keep the EDM4hep files")
        p.add_argument("--kill-calo", action="store_true",
                       help="kill test (issue 1): every worker stops tracks at the calorimeter envelopes")
        p.add_argument("--null-field", default=None, metavar="PREFIXES",
                       help="world daughters (name prefixes, comma-separated) propagated without the field "
                            "(G5NullFieldRunAction of bench/plugin)")
        p.add_argument("--uniform-field", default=None, metavar="STEPPER:PREFIXES",
                       help="world daughters with a constant field of their own (G5UniformFieldRunAction of bench/plugin)")
        p.add_argument("--core-offset", type=int, default=0,
                       help="skip this many physical cores when pinning, to share a node between measurements")
        p.add_argument("--late-limit", type=float, default=0.0, metavar="NS",
                       help="stop tracks past this retarded time (--late-limit of stack/ddsim_golden.py)")
        p.add_argument("--readout-window", type=float, default=0.0, metavar="NS",
                       help="write only what is inside the readout window (--readout-window of stack/ddsim_golden.py)")
        p.add_argument("--slab-walk", choices=["gamma", "neutron", "both"], default=None,
                       help="neutral particles cross the ECal slabs without a step per plane (--slab-walk of stack/ddsim_golden.py)")
        p.add_argument("--suspend-test", type=int, default=0,
                       help="suspend every N-th secondary track once (G5SuspendTestAction of bench/plugin), "
                            "a test of truth bookkeeping for resumed tracks, not a physics run")
        p.add_argument("--steering-arg", action="append", default=[], metavar="ARG",
                       help="extra argument for stack/ddsim_golden.py in every worker (repeatable), "
                            "for example --steering-arg=--hepem or --steering-arg=--celeritas")
        p.add_argument("--core-list", default=None,
                       type=lambda t: [int(x) for x in t.split(",")],
                       help="comma-separated physical cores to pin to (with --pin compact), for pools that share "
                            "a node evenly across sockets and core complexes")

    p = sub.add_parser("throughput")
    common(p)
    p.add_argument("--procs", type=int, default=16)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--events-per-proc", type=int, default=64)
    p.add_argument("--pin", choices=["auto", "none", "compact", "compact-mem"], default="auto", help=PIN_HELP)
    p.add_argument("--same-events", action="store_true",
                   help="every process simulates the same input events with its own seed; for long runs "
                        "on a short input file")
    p.add_argument("--first-event", type=int, default=0,
                   help="first input event (with --same-events: every process starts here)")
    p.add_argument("--rotate-events", type=int, default=0, metavar="N",
                   help="with --same-events: worker w starts at first + (w x events per process) mod N")
    p.add_argument("--same-seed", action="store_true",
                   help="every worker gets --seed (default: seed + worker index)")
    p.set_defaults(fn=cmd_throughput)

    p = sub.add_parser("memory")
    common(p)
    p.add_argument("--procs", type=int, default=16)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--events-per-proc", type=int, default=16)
    p.add_argument("--pin", choices=["auto", "none", "compact", "compact-mem"], default="auto", help=PIN_HELP)
    p.set_defaults(fn=cmd_memory)

    p = sub.add_parser("single-thread")
    common(p)
    p.add_argument("--events", type=int, default=32)
    p.add_argument("--first-event", type=int, default=0)
    p.add_argument("--core", type=int, default=0)
    p.set_defaults(fn=cmd_single_thread)

    p = sub.add_parser("costmap")
    common(p)
    p.add_argument("--procs", type=int, default=16)
    p.add_argument("--events-per-proc", type=int, default=8)
    p.set_defaults(fn=cmd_costmap)

    p = sub.add_parser("thread-scaling")
    common(p)
    p.add_argument("--threads", type=lambda s: [int(x) for x in s.split(",")], default=[1, 2, 4, 8, 16, 32, 64, 128, 256])
    p.add_argument("--events-per-thread", type=int, default=4)
    p.add_argument("--min-events", type=int, default=16)
    p.add_argument("--pin", choices=["none", "compact", "compact-mem"], default="none")
    p.set_defaults(fn=cmd_thread_scaling)

    p = sub.add_parser("packing")
    common(p)
    p.add_argument("--layouts", type=lambda s: s.split(","),
                   default="1x256,4x64,16x16,32x8,64x4,128x2,16x8,32x4,64x2,128x1".split(","))
    p.add_argument("--total-events", type=int, default=1024)
    p.add_argument("--pin", choices=["auto", "none", "compact", "compact-mem"], default="auto", help=PIN_HELP)
    p.set_defaults(fn=cmd_packing)

    p = sub.add_parser("single-particle")
    common(p, need_input=False)
    p.add_argument("--particles", type=lambda s: s.split(","), default=["e-", "gamma", "pi+", "neutron", "mu-"])
    p.add_argument("--energies", type=lambda s: [float(x) for x in s.split(",")], default=[1.0, 10.0, 100.0])
    p.add_argument("--gev-budget", type=float, default=2000.0, help="events per point = budget / energy")
    p.add_argument("--min-events", type=int, default=20)
    p.add_argument("--no-profile", action="store_true",
                   help="event action only: stock times and memory, no steps or tracks per event")
    p.set_defaults(fn=cmd_single_particle)

    p = sub.add_parser("geantino")
    common(p, need_input=False)
    p.add_argument("--events", type=int, default=200)
    p.add_argument("--multiplicity", type=int, default=500)
    p.add_argument("--energy", type=float, default=10.0)
    p.set_defaults(fn=cmd_geantino)

    p = sub.add_parser("reproducibility")
    common(p)
    p.add_argument("--events", type=int, default=16)
    p.add_argument("--first-event", type=int, default=0)
    p.add_argument("--threads", type=int, default=8)
    p.set_defaults(fn=cmd_reproducibility)

    args = ap.parse_args(argv)
    if args.out_dir is None:
        args.out_dir = os.path.splitext(os.path.abspath(args.result))[0] + ".work"
    if os.path.isdir(args.out_dir):
        shutil.rmtree(args.out_dir)
    sys.path.insert(0, HERE)
    global CORE_OFFSET, CORE_LIST
    CORE_OFFSET = args.core_offset
    CORE_LIST = args.core_list
    if getattr(args, "kill_calo", False):
        STEERING_EXTRA.append("--kill-calo")
    if getattr(args, "late_limit", 0):
        STEERING_EXTRA.extend(["--late-limit", str(args.late_limit)])
    if getattr(args, "readout_window", 0):
        STEERING_EXTRA.extend(["--readout-window", str(args.readout_window)])
    if getattr(args, "slab_walk", None):
        STEERING_EXTRA.extend(["--slab-walk", args.slab_walk])
    if getattr(args, "null_field", None) is not None:
        STEERING_EXTRA.extend(["--null-field", args.null_field])
    if getattr(args, "uniform_field", None) is not None:
        STEERING_EXTRA.extend(["--uniform-field", args.uniform_field])
    if getattr(args, "suspend_test", 0):
        STEERING_EXTRA.extend(["--suspend-test", str(args.suspend_test)])
    STEERING_EXTRA.extend(getattr(args, "steering_arg", []))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
