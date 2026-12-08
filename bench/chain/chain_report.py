#!/usr/bin/env python3
"""Tables for docs/benchmarks/chain.md from the stage results (stage.py) and identity checks (fingerprint.py).

    chain_report.py <result json>... [--compare <compare json>...] [--md out.md] [--json out.json]
"""
import argparse
import json
import os


def cfg_summary(r):
    import yaml
    try:
        c = yaml.safe_load(open(r["config"]))
    except (OSError, KeyError):
        return {}
    out = {}
    for k in ("threads", "processes", "merge_slices", "work_root"):
        if k in c:
            out[k] = c[k]
    out["set"] = (c.get("_geant5") or {}).get("set", [])
    return out


def stage_config(r, path):
    """The stage config of a result: cfg_<label>.yaml next to the result file (as the results directory keeps it),
    else the path the job recorded."""
    import yaml
    local = os.path.join(os.path.dirname(os.path.abspath(path)), "cfg_%s.yaml" % r.get("label"))
    return yaml.safe_load(open(local if os.path.exists(local) else r["config"]))


def fix_package_events(r, cfg=None):
    """Packaging units are chunks of 1,000 events, but the last chunk of the 16,384-event release holds 384: the
    per-event figures of stage.py (units x 1,000) are recomputed over the events actually packaged."""
    if r["stage"] != "package" or r.get("units_ok") != r.get("units"):
        return r
    n = int(cfg["release_events"])
    per = [u for u in r["per_unit"] if u.get("rc") == 0]
    per_all = r["per_unit"]
    wall = max(u["container_end"] for u in per_all) - min(u["container_start"] for u in per_all)
    inproc = sum(u["wall_s"] for u in per) / r["concurrency"]
    cpu = sum(u["user_s"] + u["sys_s"] for u in per)
    f = r["events_total"] / float(n)
    r = dict(r)
    r.update({"events_total": n, "node_ms_per_event_outer": round(1000.0 * wall / n, 3),
              "events_per_node_hour_outer": round(3600.0 * n / wall, 1),
              "node_ms_per_event_in_process": round(1000.0 * inproc / n, 3),
              "events_per_node_hour_in_process": round(3600.0 * n / inproc, 1),
              "cpu_node_ms_per_event": round(1000.0 * cpu / n / 128, 3),
              "node_busy_cpu_node_ms_per_event": round(r["node_busy_cpu_node_ms_per_event"] * f, 3),
              "node_iowait_s_per_event": round(r["node_iowait_s_per_event"] * f, 4)})
    return r


def container_span(r):
    """Outer time by the ledger convention: first container start to last container exit, from the per-unit records
    (stage.py's own wall time also includes its polling and can be a few seconds longer)."""
    per = r.get("per_unit", [])
    if r.get("units_ok") != r.get("units") or not per:
        return r
    span = max(u["container_end"] for u in per) - min(u["container_start"] for u in per)
    r = dict(r)
    r["wall_s_first_start_to_last_exit"] = round(span, 2)
    n = r["events_total"]
    r["node_ms_per_event_outer"] = round(1000.0 * span / n, 3)
    r["events_per_node_hour_outer"] = round(3600.0 * n / span, 1)
    return r


def row(r, path):
    r = fix_package_events(container_span(r), stage_config(r, path))
    c = cfg_summary(r)
    per = r.get("per_unit", [])
    return {
        "role": r.get("label"), "stage": r["stage"], "job": r.get("slurm_job_id"), "host": r.get("host"),
        "units": r["units"], "units_ok": r["units_ok"], "concurrency": r["concurrency"],
        "threads": c.get("threads"), "slices": c.get("processes"), "set": c.get("set"),
        "fs": "CFS" if r["runs_dir"].startswith("/global/cfs") else ("tmp" if r["runs_dir"].startswith("/tmp")
                                                                     else "scratch"),
        "events": r.get("events_total"), "wall_s": r.get("wall_s_first_start_to_last_exit"),
        "outer_node_ms": r.get("node_ms_per_event_outer"), "outer_eph": r.get("events_per_node_hour_outer"),
        "inproc_node_ms": r.get("node_ms_per_event_in_process"),
        "inproc_eph": r.get("events_per_node_hour_in_process"),
        "cpu_node_ms": r.get("cpu_node_ms_per_event"), "node_busy_cpu_node_ms": r.get("node_busy_cpu_node_ms_per_event"),
        # busy cores of 128 (the basis of the CPU columns); stage.py's node_busy_core_fraction is over 256 threads
        "busy_fraction": round(r["node_busy_cpu_node_ms_per_event"] / r["node_ms_per_event_outer"], 4)
        if r.get("node_busy_cpu_node_ms_per_event") and r.get("node_ms_per_event_outer") else None, "iowait_s_per_event": r.get("node_iowait_s_per_event"),
        "peak_rss_gib_node": r.get("peak_rss_gib_per_node"), "peak_used_gib_node": r.get("peak_node_used_gib"),
        "peak_rss_gib_unit": r.get("peak_rss_gib_per_unit_max"),
        "container_overhead_s": r.get("container_overhead_s_mean"),
        "process_wall_s_mean": r.get("process_wall_s_mean"), "process_wall_s_max": r.get("process_wall_s_max"),
        "first_start_spread_s": round(max(u["start"] for u in per if "start" in u)
                                      - min(u["start"] for u in per if "start" in u), 1) if per and all("start" in u for u in per) else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+")
    ap.add_argument("--compare", nargs="*", default=[])
    ap.add_argument("--md", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    rows = [row(json.load(open(p)), p) for p in a.results]
    cmps = []
    for p in a.compare:
        c = json.load(open(p))
        cmps.append({"file": os.path.basename(p), "summary": c["summary"], "identical": c["identical"]})
    cols = ["role", "stage", "job", "units_ok", "concurrency", "threads", "slices", "fs", "events", "wall_s",
            "outer_node_ms", "inproc_node_ms", "cpu_node_ms", "node_busy_cpu_node_ms", "busy_fraction",
            "iowait_s_per_event", "peak_rss_gib_node", "peak_used_gib_node", "container_overhead_s"]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r[k] is None else str(r[k]) for k in cols) + " |")
    if cmps:
        lines += ["", "| comparison | result |", "|---|---|"]
        lines += ["| %s | %s |" % (c["file"], c["summary"]) for c in cmps]
    md = "\n".join(lines)
    print(md)
    if a.md:
        open(a.md, "w").write(md + "\n")
    if a.json:
        json.dump({"rows": rows, "comparisons": cmps}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
