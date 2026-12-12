#!/usr/bin/env python3
"""Result file of one node of a generation measurement (bench/generation/gen_node.sh).

Headline (ledger convention): all showered events of the node divided by the time from the
start of the container to its exit. In-loop: the same events divided by the time from the
start of the first `generate_events` to the end of the last one.
"""
import subprocess
import argparse
import glob
import json
import os
import statistics


def version(tarball):
    """The MadGraph version written in the process file."""
    r = subprocess.run(["tar", "-xzOf", tarball, "--occurrence=1", "madgraph_process/MGMEVersion.txt"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    return r.stdout.strip() or "(version not found)"


ap = argparse.ArgumentParser()
ap.add_argument("--label", required=True)
ap.add_argument("--out-dir", required=True)
ap.add_argument("--result", required=True)
ap.add_argument("--tarball", required=True)
ap.add_argument("--args", default="")
a = ap.parse_args()

node = json.load(open(os.path.join(a.out_dir, "node.json")))
runs = []
for f in sorted(glob.glob(os.path.join(a.out_dir, "run_*", "run.json"))):
    r = json.load(open(f))
    r["dir"] = os.path.basename(os.path.dirname(f))
    runs.append(r)
ok = [r for r in runs if r["rc"] == 0 and r["events_out"] > 0]

hz = os.sysconf("SC_CLK_TCK")
ncpu = os.cpu_count()
samples = []
for line in open(os.path.join(a.out_dir, "node_samples.txt")):
    p = line.split()
    try:
        cpu = [int(x) for x in p[2:10]]
        i = p.index("RSS")
        mem = dict(zip(p[i::2], (int(x) for x in p[i + 1::2])))
        samples.append((float(p[0]), cpu, mem))
    except (ValueError, IndexError):
        continue


def busy(v):  # user + nice + system + irq + softirq, seconds summed over logical CPUs
    return (v[0] + v[1] + v[2] + v[5] + v[6]) / hz


t0, t1 = node["t0"], node["t1"]
wall = t1 - t0
n_out = sum(r["events_out"] for r in ok)
n_req = sum(r["events_requested"] for r in ok)
s_in = [x for x in samples if t0 <= x[0] <= t1]
cpu_s = busy(s_in[-1][1]) - busy(s_in[0][1]) if len(s_in) > 1 else 0.0
gib = 1024.0 ** 2  # kB per GiB
res = {
    "schema": "geant5-bench/1", "measurement": "generation_packed", "label": a.label,
    "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "git_commit": os.environ.get("G5_GIT_COMMIT"),
    "image": "ghcr.io/opendatadetector/sw:pr-9 (digest in stack/image.env)", "host": os.uname().nodename,
    "generator": "MadGraph5_aMC@NLO %s, FxFx p p > t t~ + 0,1,2 j [QCD], Pythia 8.313 shower" % version(a.tarball),
    "process_tarball": a.tarball, "driver_args": a.args, "logical_cpus": ncpu,
    "runs_started": len(runs), "runs_ok": len(ok),
    "runs_failed": [r["dir"] for r in runs if r not in ok],
    "events_requested": n_req, "events_out": n_out,
    "survival": round(n_out / n_req, 4) if n_req else None,
    "wall_s": round(wall, 1), "node_cpu_s": round(cpu_s, 1),
    "utilisation": round(cpu_s / (wall * ncpu), 4) if wall > 0 else None,
    "peak_rss_gib_per_node": round(max(x[2].get("RSS", 0) for x in s_in) / gib, 2) if s_in else None,
    "peak_node_memory_used_gib": round(max(x[2].get("USED", 0) for x in s_in) / gib, 2) if s_in else None,
    "peak_node_local_files_gib": round(max(x[2].get("TMP", 0) for x in s_in) / gib, 2) if s_in else None,
    "memory_note": "peak_rss_gib_per_node: largest 5 s sample of the summed RSS of all processes of the user "
                   "on the node (shared pages counted once per process). peak_node_memory_used_gib: "
                   "MemTotal - MemAvailable, includes the node-local work area in memory-backed /tmp.",
}
if ok and n_out:
    g0 = min(r["t_gen0"] for r in ok)
    g1 = max(r["t_gen1"] for r in ok)
    res["events_per_node_hour"] = round(n_out / wall * 3600.0, 1)
    res["node_ms_per_event"] = round(1000.0 * wall / n_out, 2)
    res["in_loop_wall_s"] = round(g1 - g0, 1)
    res["events_per_node_hour_in_loop"] = round(n_out / (g1 - g0) * 3600.0, 1)
    res["cpu_s_per_event"] = round(cpu_s / n_out, 3)
    res["start_to_first_run_s"] = round(g0 - t0, 1)
    res["last_run_to_exit_s"] = round(t1 - g1, 1)
    durs = [r["t_end"] - r["t_start"] for r in ok]
    res["run_wall_s"] = {"mean": round(statistics.mean(durs), 1), "min": round(min(durs), 1),
                         "max": round(max(durs), 1)}
    ph = {"staging": [], "matrix_elements": [], "collect_and_prepare": [], "shower": []}
    for r in ok:
        m = r["marks"]
        ph["staging"].append(r["t_staged"] - r["t_start"])
        if "me_start" in m and "me_end" in m:
            ph["matrix_elements"].append(m["me_end"] - m["me_start"])
        if "me_end" in m and "shower_start" in m:
            ph["collect_and_prepare"].append(m["shower_start"] - m["me_end"])
        if "shower_start" in m and "run_complete" in m:
            ph["shower"].append(m["run_complete"] - m["shower_start"])
    res["phase_wall_s_mean"] = {k: round(statistics.mean(v), 1) for k, v in ph.items() if v}
    fx = [r["fxfx_xs_pb_as_printed"][0] for r in ok if len(r["fxfx_xs_pb_as_printed"]) == 1]
    if len(fx) > 1:
        res["fxfx_xs_as_printed"] = {"runs": len(fx), "mean": statistics.mean(fx), "sd": statistics.stdev(fx)}
    res["max_rss_mb_largest_process"] = round(max(r["time_v"].get("max_rss_kb", 0) for r in ok) / 1024.0, 1)
    res["hepmc_bytes_per_event_compressed"] = round(sum(r["hepmc_bytes"] for r in ok) / n_out, 1)
res["runs"] = [{k: r[k] for k in ("dir", "seed", "rc", "events_out", "t_start", "t_end",
                                  "fxfx_xs_pb_as_printed", "lhe_xs_pb")} for r in runs]
json.dump(res, open(a.result, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "runs"}, indent=1))
