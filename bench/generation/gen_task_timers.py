#!/usr/bin/env python3
"""MadGraph's own task timers, summed over all channel jobs of a packed node, and their share of the CPU of the node.

    gen_task_timers.py <out.json> <node dir>:<result json> [...]     node dirs with run_*/channel_logs.tgz (plan line #keep_logs)
"""
import collections, glob, json, os, re, sys, tarfile
res = {}
for nd in sys.argv[2:]:
    path, rj = (nd.split(":") + [None])[:2]; d = json.load(open(rj)); t = collections.Counter(); p = collections.Counter(); us = 0; n = 0
    for f in sorted(glob.glob(path + "/run_*/run.json")):
        r = json.load(open(f)); us += r["time_v"]["user_s"] + r["time_v"]["sys_s"]
        with tarfile.open(f.replace("run.json", "channel_logs.tgz")) as z:
            for m in z:
                if not m.name.endswith("log_MINT2.txt"): continue
                x = dict(re.findall(r"Time spent in (\S+?)\s*:\s*([-0-9.Ee+]+)", z.extractfile(m).read().decode(errors="replace"))); n += 1
                if "Total" not in x: raise SystemExit("no timers in %s of %s" % (m.name, f))
                for k, v in x.items(): t[k] += float(v)
                p[re.search(r"(P0_\w+)/", m.name)[1]] += float(x["Total"])
    T = t.pop("Total")
    res[os.path.basename(path)] = {"job": d["slurm_job_id"], "channel_jobs": n, "node_cpu_s": d["node_cpu_s"], "runs_cpu_share_of_node": us / d["node_cpu_s"],
        "channel_timers_share_of_node": T / d["node_cpu_s"], "utilisation": d["utilisation"], "task_share": {k: v / T for k, v in t.most_common()}, "subprocess_share": {k: v / T for k, v in p.most_common(6)}}
    r = res[os.path.basename(path)]; print(os.path.basename(path), n, "runs %.4f timers %.4f" % (r["runs_cpu_share_of_node"], r["channel_timers_share_of_node"]), {k: round(100 * v, 1) for k, v in list(r["task_share"].items())[:9]}, {k: round(100 * v, 1) for k, v in list(r["subprocess_share"].items())[:3]})
json.dump(res, open(sys.argv[1], "w"), indent=1)
