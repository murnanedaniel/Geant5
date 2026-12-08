#!/usr/bin/env python3
"""Summarise one digi_reco_v23.sh pool: node-ms per event outer and in the event loop, CPU per event,
start-up per run, and the per-algorithm time of ACTS (timing.csv), summed over runs."""
import argparse, csv, datetime, glob, json, os, re, socket

ap = argparse.ArgumentParser()
for k in ("work", "pool", "image", "repo", "result", "rcs"):
    ap.add_argument("--" + k, required=True)
for k in ("events", "threads"):
    ap.add_argument("--" + k, type=int, required=True)
for k in ("t0", "t1"):
    ap.add_argument("--" + k, type=float, required=True)
a = ap.parse_args()

runs, algos = [], {}
for d in sorted(glob.glob(os.path.join(a.work, "runs", "*")), key=lambda p: int(os.path.basename(p))):
    r = {"run": int(os.path.basename(d))}
    try:
        r.update(json.load(open(os.path.join(d, "cpu.json"))))
    except (OSError, ValueError):
        r["rc"] = None
    t = os.path.join(d, "timing.csv")
    if os.path.exists(t):
        for row in csv.DictReader(open(t)):
            name = row.get("identifier")
            algos[name] = algos.get(name, 0.0) + float(row.get("time_total_s", 0) or 0)
    r["outputs_bytes"] = sum(os.path.getsize(p) for p in glob.glob(os.path.join(d, "**", "*"), recursive=True)
                             if os.path.isfile(p))
    runs.append(r)

ok = [r for r in runs if r.get("rc") == 0]
n_ev = sum(a.events for _ in ok)
wall = a.t1 - a.t0
res = {
    "schema": "geant5-digi-reco/1", "measurement": "digi-reco-v23",
    "date_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "host": socket.gethostname(),
    "image": a.image, "repo": a.repo, "pool": a.pool, "events_per_run": a.events, "threads_per_run": a.threads,
    "runs": len(runs), "runs_ok": len(ok), "wall_s_first_start_to_last_exit": round(wall, 2),
}
if ok:
    res["events_total"] = n_ev
    res["events_per_node_hour_outer"] = round(3600.0 * n_ev / wall, 1)
    res["node_ms_per_event_outer"] = round(1000.0 * wall / n_ev, 2)
    cpu = sum(r["user_s"] + r["sys_s"] for r in ok)
    res["cpu_s_per_event"] = round(cpu / n_ev, 4)
    res["cpu_node_ms_per_event"] = round(1000.0 * cpu / n_ev / 128, 2)
    # Inside the Python process of each run (container start-up left out): the sum over runs of
    # events / process wall time, the same construction as the suite's in-loop rate.
    rate = sum(a.events / r["wall_s"] for r in ok)
    res["events_per_node_hour_in_process"] = round(3600.0 * rate, 1)
    res["node_ms_per_event_in_process"] = round(1000.0 / rate, 2)
    res["process_wall_s_mean"] = round(sum(r["wall_s"] for r in ok) / len(ok), 1)
    res["container_overhead_s"] = round(wall - max(r["end"] for r in ok) + min(r["start"] for r in ok), 1)
    res["peak_rss_gib_per_run_max"] = round(max(r["maxrss_kb"] for r in ok) / 2**20, 2)
    res["output_mb_per_event"] = round(sum(r["outputs_bytes"] for r in ok) / n_ev / 1e6, 3)
tot = sum(algos.values())
if ok:
    # Thread-seconds inside ACTS algorithms, readers and writers (timing.csv), per event.
    res["acts_thread_s_per_event"] = round(tot / n_ev, 4)
res["algorithms"] = [{"name": k, "time_s": round(v, 2), "share": round(v / tot, 4) if tot else 0}
                     for k, v in sorted(algos.items(), key=lambda kv: -kv[1])]
res["per_run"] = runs
json.dump(res, open(a.result, "w"), indent=1)
print({k: v for k, v in res.items() if k not in ("algorithms", "per_run")})
