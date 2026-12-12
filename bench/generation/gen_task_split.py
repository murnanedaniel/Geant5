#!/usr/bin/env python3
"""MadGraph's task timers by subprocess, and the CPU of the runs outside the channel jobs, for packs of a job.

    gen_task_split.py <out.json> <pack dir>:<pack json> [...]     pack dirs with run_*/channel_logs.tgz (#keep_logs)

For every pack: CPU of all processes of the node (node_cpu_s of the pack json), CPU of the 24 runs (time -v user + sys),
the channel-job timers (log_MINT2.txt, "Time spent in <task>") summed by subprocess and task, and the wall time of the
shower phase of every run (marks shower_start to run_complete) times its shower jobs.
"""
import collections, glob, json, os, re, sys, tarfile
res = {}
for arg in sys.argv[2:]:
    path, pj = arg.split(":")
    d = json.load(open(pj))
    tab = collections.defaultdict(collections.Counter)
    runs_cpu = shower = 0.0
    n = 0
    for f in sorted(glob.glob(path + "/run_*/run.json")):
        r = json.load(open(f))
        runs_cpu += r["time_v"]["user_s"] + r["time_v"]["sys_s"]
        m = r["marks"]
        shower += (m["run_complete"] - m["shower_start"]) * r["shower_jobs"]
        with tarfile.open(f.replace("run.json", "channel_logs.tgz")) as z:
            for mem in z:
                if not mem.name.endswith("log_MINT2.txt"):
                    continue
                x = re.findall(r"Time spent in (\S+?)\s*:\s*([-0-9.Ee+]+)", z.extractfile(mem).read().decode(errors="replace"))
                if [k for k, _ in x].count("Total") != 1:
                    raise SystemExit("not one complete timer block in %s of %s" % (mem.name, f))
                sub = re.search(r"(P0_\w+)/", mem.name).group(1)
                n += 1
                for k, v in x:
                    tab[sub][k] += float(v)
    res[os.path.basename(path)] = {"node_cpu_s": d["node_cpu_s"], "wall_s": d["wall_s"], "events_out": d["events_out"],
                                   "node_ms_per_event": 1000 * d["wall_s"] / d["events_out"], "runs_cpu_s": runs_cpu,
                                   "shower_phase_cpu_s_upper": shower, "channel_jobs": n,
                                   "timers": {s: dict(c) for s, c in tab.items()}}
    print(os.path.basename(path), n, "channel jobs")
json.dump(res, open(sys.argv[1], "w"), indent=1)
