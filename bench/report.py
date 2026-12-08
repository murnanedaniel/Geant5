#!/usr/bin/env python3
"""Tables and plots of a baseline result directory.

  stack/run_in_image.sh python3 bench/report.py <result dir> [<more result dirs>] --out <dir>

Reads the JSON files written by bench/bench.py and the other tools (later directories
override earlier ones, file by file), writes Markdown tables to <dir>/tables.md, plots to
<dir>/img/*.png, and the headline numbers to <dir>/summary.json. Needs matplotlib.
"""
import argparse
import json
import math
import os
import statistics
import sys

BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#666666"
INK = "#191919"


def load(dirs, name):
    for d in reversed(dirs):
        p = os.path.join(d, name)
        if os.path.exists(p):
            with open(p) as f:
                return json.load(f)
    return None


def long_run_rate(dirs, prefix, workers):
    """Events per hour without the end-of-run tail, from the per-worker plugin files
    (<result dir>/plugins/<prefix>_<tag>.json). See bench.py, long_run_events_per_s."""
    total = 0.0
    for w in workers:
        if "long_run_events_per_s" in w:
            total += w["long_run_events_per_s"]
            continue
        b = load(dirs, os.path.join("plugins", "%s_%s.json" % (prefix, w["tag"]))) or \
            load(dirs, os.path.join(prefix, "%s.json" % w["tag"]))
        if b is None:
            return None
        later = [e["cycle_wall_s"] for e in b["events"] if e["cycle_wall_s"] != e["wall_s"]]
        if not later:
            return None
        total += w["threads"] * len(later) / sum(later)
    return 3600.0 * total


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out) + "\n"


def fmt(x, nd=1):
    if x is None:
        return ""
    if isinstance(x, int):
        return "{:,}".format(x)
    return "{:,.{}f}".format(x, nd)


def setup_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#bbbbbb")
    ax.tick_params(colors=GREY, labelsize=9)
    ax.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)


def barh(plt, rows, key, label, title, path, n=12, value="time_share", xlabel="Share of stepping time (%)"):
    rows = rows[:n][::-1]
    fig, ax = plt.subplots(figsize=(7.2, 0.36 * len(rows) + 1.2))
    vals = [100 * r[value] for r in rows]
    ax.barh([label(r) for r in rows], vals, color=BLUE, height=0.62)
    for i, v in enumerate(vals):
        ax.text(v + max(vals) * 0.01, i, "%.1f" % v, va="center", fontsize=9, color=INK)
    setup_axes(ax)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(xlabel, color=GREY, fontsize=9)
    ax.set_title(title, loc="left", fontsize=11, color=INK)
    ax.set_xlim(0, max(vals) * 1.12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def linfit(x, y):
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    syy = sum((b - my) ** 2 for b in y)
    slope = sxy / sxx if sxx else 0.0
    icpt = my - slope * mx
    r2 = (sxy * sxy) / (sxx * syy) if sxx and syy else 0.0
    resid = [b - (icpt + slope * a) for a, b in zip(x, y)]
    rms_rel = math.sqrt(sum(e * e for e in resid) / n) / my if my else 0.0
    return slope, icpt, r2, rms_rel


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    img = os.path.join(a.out, "img")
    os.makedirs(img, exist_ok=True)
    T = []
    S = {}

    # ---- throughput
    reps = [load(a.dirs, "throughput_16x8_rep%d.json" % i) for i in (1, 2, 3)]
    reps = [r for r in reps if r and r["pool"].get("all_ok")]
    rows = []
    extra = [("seed 2002", load(a.dirs, "throughput_16x8_seed2002.json")), ("pinned", load(a.dirs, "throughput_16x8_pinned.json"))]
    extra.append(("long run, 1,024 events per process", load(a.dirs, "throughput_16x8_longrun.json")))
    prefixes = {"repeat 1": "plugin_rep1", "repeat 2": "plugin_rep2", "repeat 3": "plugin_rep3", "seed 2002": "seed2002",
                "pinned": "pinned", "long run, 1,024 events per process": "plugin_longrun"}
    lr_reps = []
    for name, r in [("repeat %d" % (i + 1), r) for i, r in enumerate(reps)] + extra:
        if not r or not r["pool"].get("all_ok"):
            continue
        p = r["pool"]
        lr = long_run_rate(a.dirs, prefixes[name], r["workers"])
        if name.startswith("repeat") and lr:
            lr_reps.append(lr)
        if name.startswith("long run"):
            S["long_run_measured"] = {"steady": p["events_per_node_hour_steady"], "outer": p["events_per_node_hour_outer"],
                                      "long_run_estimate": lr, "cpu_s_per_event": p["cpu_s_per_event_loop"],
                                      "events": p["total_events"], "wall_s": p["outer_wall_s"],
                                      "peak_node_rss_gb": p["peak_sum_worker_rss_gb"],
                                      "max_worker_rss_gb": round(p["max_worker_peak_rss_mb"] / 1024.0, 2)}
        rows.append([name, r["slurm_job_id"], r["host"], fmt(p["total_events"]), fmt(p["events_per_node_hour_steady"], 0),
                     fmt(lr, 0) if lr else "",
                     fmt(p["node_ms_per_event_steady"], 1), fmt(p["events_per_node_hour_at_production_run_length"], 0),
                     fmt(p["events_per_node_hour_outer"], 0), fmt(3.6e6 / p["events_per_node_hour_outer"], 1),
                     fmt(p["cpu_s_per_event_loop"], 2),
                     fmt(p["mean_init_and_exit_wall_s"], 0), fmt(p["max_worker_peak_rss_mb"] / 1024.0, 2),
                     fmt(p["peak_sum_worker_rss_gb"], 1), fmt(p["output_mb_per_event"], 2)])
    T.append("## Throughput, 16 processes x 8 threads\n\n" + md_table(
        ["Run", "Job", "Host", "Events", "Events per node-hour (event loop)", "Without the end-of-run tail", "In-loop node-ms per event", "At production run length",
         "First start to last exit (outer)", "Outer node-ms per event", "CPU-s per event", "Start-up and exit (s)", "Peak RSS per worker (GiB)",
         "Peak RSS, node (GiB)", "Output MB per event"], rows))
    if reps:
        st = [r["pool"]["events_per_node_hour_steady"] for r in reps]
        if lr_reps:
            S["throughput_long_run_estimate_mean"] = round(statistics.mean(lr_reps), 1)
            S["throughput_long_run_estimate_values"] = [round(v, 1) for v in lr_reps]
        S["throughput_steady_mean"] = round(statistics.mean(st), 1)
        S["throughput_steady_values"] = st
        S["throughput_steady_spread_pct"] = round(100 * (max(st) - min(st)) / statistics.mean(st), 2)
        S["node_ms_per_event"] = round(3.6e6 / statistics.mean(st), 1)
        S["throughput_production_length_mean"] = round(statistics.mean(
            r["pool"]["events_per_node_hour_at_production_run_length"] for r in reps), 1)
        S["cpu_s_per_event_16x8"] = round(statistics.mean(r["pool"]["cpu_s_per_event_loop"] for r in reps), 3)
        S["peak_rss_worker_gb"] = round(max(r["pool"]["max_worker_peak_rss_mb"] for r in reps) / 1024.0, 2)
        S["peak_rss_node_gb"] = round(max(r["pool"]["peak_sum_worker_rss_gb"] for r in reps), 1)
        S["init_s"] = round(statistics.mean(r["pool"]["mean_init_and_exit_wall_s"] for r in reps), 1)
        S["output_mb_per_event"] = reps[0]["pool"]["output_mb_per_event"]

    xt = load(a.dirs, "xcheck_throughput_16x8.json")
    x1 = load(a.dirs, "xcheck_single_thread.json")
    if xt and x1:
        p = xt["pool"]
        lr = long_run_rate(a.dirs, "xcheck", xt["workers"])
        T.append("## Cross-check on the input and layout of the imported ledger row (16 x 8, 32 events per process)\n\n" + md_table(
            ["Quantity", "Imported row (sw:pr-8, 2026-11-23)", "This suite (sw:pr-9)"],
            [["Events per node-hour, first start to last exit", "6,517", fmt(p["events_per_node_hour_outer"], 0)],
             ["Events per node-hour, event loop", "6,666 (includes start-up of each process)", fmt(p["events_per_node_hour_steady"], 0)],
             ["Start-up and exit per process (s)", "about 90", fmt(p["mean_init_and_exit_wall_s"], 0)],
             ["CPU-s per event, one thread, first 16 events", "27.6", fmt(x1["cpu_s_per_event"], 2)]]))
        S["xcheck"] = {"outer": p["events_per_node_hour_outer"], "steady": p["events_per_node_hour_steady"],
                       "init_s": p["mean_init_and_exit_wall_s"], "t1_cpu_s": x1["cpu_s_per_event"], "job": xt["slurm_job_id"]}

    # ---- single thread
    st1 = load(a.dirs, "single_thread.json")
    if st1 and st1.get("cpu_s_per_event"):
        w = st1["workers"][0]
        ev = st1["per_event"]
        cyc = [e["cycle_cpu_s"] for e in ev]
        inev = [e["cpu_s"] for e in ev]
        S["single_thread_cpu_s_per_event"] = st1["cpu_s_per_event"]
        S["single_thread_in_event_cpu_s"] = round(statistics.mean(inev), 3)
        S["single_thread_rss_gb"] = round(w["peak_rss_mb"] / 1024.0, 2)
        T.append("## One process, one thread, idle node\n\n" + md_table(
            ["Events", "CPU-s per event (event loop)", "CPU-s per event (inside the event action)", "Median", "Min", "Max",
             "Peak RSS (GiB)", "Start-up and exit (s)", "Job", "Host"],
            [[w["events"], fmt(st1["cpu_s_per_event"], 2), fmt(statistics.mean(inev), 2), fmt(statistics.median(cyc), 2),
              fmt(min(cyc), 2), fmt(max(cyc), 2), fmt(w["peak_rss_mb"] / 1024.0, 2), fmt(w["init_and_exit_wall_s"], 0),
              st1["slurm_job_id"], st1["host"]]]))

    # ---- cost map
    cmr = load(a.dirs, "costmap.json")
    if cmr and "costmap" in cmr:
        cm = cmr["costmap"]
        t = cm["totals"]
        ov = cmr.get("profiler_overhead", {})
        S["costmap_events"] = t["events"]
        S["steps_per_event"] = t["steps_per_event"]
        S["tracks_per_event"] = t["tracks_per_event"]
        S["mean_ns_per_step"] = t["mean_ns_per_step"]
        S["share_outside_stepping"] = t["share_outside_stepping_in_event"]
        S["profiler_overhead_ratio"] = ov.get("ratio")
        T.append("## Cost map totals\n\n" + md_table(
            ["Events", "Steps per event", "Tracks per event", "Mean time per step (ns)", "CPU-s per event, profiled",
             "Share of event time outside stepping", "Profiler slow-down"],
            [[t["events"], fmt(t["steps_per_event"], 0), fmt(t["tracks_per_event"], 0), fmt(t["mean_ns_per_step"], 0),
              fmt(t["event_cpu_s_per_event"], 2), "%.1f%%" % (100 * t["share_outside_stepping_in_event"]),
              "x%.3f" % ov["ratio"] if ov.get("ratio") else ""]]))

        def tab(title, rows, cols, n=None):
            body = []
            for r in rows[:n] if n else rows:
                body.append([r[c] for c in cols] + ["%.1f%%" % (100 * r["time_share"]), "%.1f%%" % (100 * r["step_share"]),
                                                   fmt(r["ns_per_step"], 0), fmt(r["steps"] / t["events"], 0),
                                                   fmt(r["mean_step_mm"], 2)])
            T.append("## " + title + "\n\n" + md_table(
                [c.capitalize() for c in cols] + ["Time", "Steps", "ns per step", "Steps per event", "Mean step (mm)"], body))
        tab("Cost by subdetector", cm["by_subdetector"], ["subdetector"])
        tab("Cost by subdetector and material", cm["by_subdetector_material"], ["subdetector", "material", "sensitive"], 20)
        tab("Cost by particle type", cm["by_particle"], ["particle"])
        tab("Cost by process that limited the step", cm["by_process"], ["process"], 16)
        tab("Cost by kinetic energy before the step", sorted(cm["by_energy"], key=lambda r: -r["time_share"]), ["energy"])
        tab("Cost by particle and process", cm["by_particle_process"], ["particle", "process"], 20)
        tab("Largest cells: subdetector, particle, process", cm["top_joint"], ["subdetector", "particle", "process"], 25)
        tab("Cost by particle and energy", cm["by_particle_energy"], ["particle", "energy"], 20)
        T.append("## Tracks by particle type\n\n" + md_table(
            ["Particle", "Tracks per event", "Share", "Mean kinetic energy at creation (MeV)"],
            [[r["particle"], fmt(r["tracks"] / t["events"], 0), "%.1f%%" % (100 * r["track_share"]), fmt(r["mean_ekin_mev"], 3)]
             for r in cm["tracks_by_particle"]]))
        T.append("## Tracks by particle type and creator process\n\n" + md_table(
            ["Particle", "Creator process", "Tracks per event", "Share", "Mean kinetic energy at creation (MeV)"],
            [[r["particle"], r["creator_process"], fmt(r["tracks"] / t["events"], 0), "%.1f%%" % (100 * r["track_share"]),
              fmt(r["mean_ekin_mev"], 3)] for r in cm["tracks_by_particle_creator"][:16]]))
        S["top5_joint"] = [{k: r[k] for k in ("subdetector", "particle", "process", "time_share", "step_share")}
                           for r in cm["top_joint"][:5]]
        S["by_subdetector"] = {r["subdetector"]: r["time_share"] for r in cm["by_subdetector"]}
        S["by_particle"] = {r["particle"]: r["time_share"] for r in cm["by_particle"]}
        S["by_process"] = {r["process"]: r["time_share"] for r in cm["by_process"][:12]}
        barh(plt, cm["by_subdetector"], "subdetector", lambda r: r["subdetector"], "Stepping time by subdetector",
             os.path.join(img, "cost_by_subdetector.png"))
        barh(plt, cm["by_particle"], "particle", lambda r: r["particle"], "Stepping time by particle type",
             os.path.join(img, "cost_by_particle.png"))
        barh(plt, cm["by_process"], "process", lambda r: r["process"], "Stepping time by process that limited the step",
             os.path.join(img, "cost_by_process.png"))
        barh(plt, cm["top_joint"], "joint", lambda r: "%s / %s / %s" % (r["subdetector"], r["particle"], r["process"]),
             "Largest cells of the cost map", os.path.join(img, "cost_top_cells.png"), n=15)

        # ---- scaling of time with counts, per event
        ev = cm["events"]
        plain = cm.get("events_plain") or []
        fits = []
        panels = []
        y = [e["cpu_s"] for e in ev]
        for key, label in (("primaries", "Primary particles"), ("tracks", "Tracks"), ("steps", "Steps")):
            x = [e[key] for e in ev]
            slope, icpt, r2, rms = linfit(x, y)
            fits.append([label, "cost map run, with profiler", len(x), "%.3g" % slope, "%.2f" % icpt, "%.3f" % r2,
                         "%.1f%%" % (100 * rms)])
            panels.append((label, x, y, slope, icpt, r2))
        thr = reps[0] if reps else None
        gs = load(a.dirs, "gate_sample_rep1.json")
        if thr and gs:
            xs_h, xs_p, ys = [], [], []
            for wi, w in enumerate(sorted(thr["workers"], key=lambda w: w["tag"])):
                pj = load(a.dirs, os.path.join("plugin_rep1", w["tag"] + ".json"))
                if pj is None and os.path.exists(w.get("plugin_json", "")):
                    with open(w["plugin_json"]) as f:
                        pj = json.load(f)
                if pj is None:
                    continue
                for e in pj["events"]:
                    # The plugin numbers events per process from zero; the event header keeps
                    # the number the event has in the input file.
                    g = gs["events"].get("%d:%d" % (wi, w.get("first_event", 0) + e["event"]))
                    if not g:
                        continue
                    hits = g["n_hits:tracker"] + sum(v for k, v in g.items() if k.startswith("n_cells:") and
                                                       k.split(":")[1] not in ("ECal", "HCal"))
                    xs_h.append(hits)
                    xs_p.append(e["primaries"])
                    ys.append(e["cpu_s"])
            if ys:
                for label, x in (("Primary particles", xs_p), ("Stored hits and cells", xs_h)):
                    slope, icpt, r2, rms = linfit(x, ys)
                    fits.append([label, "throughput repeat 1, no profiler", len(x), "%.3g" % slope, "%.2f" % icpt,
                                 "%.3f" % r2, "%.1f%%" % (100 * rms)])
                panels.append(("Stored hits and cells", xs_h, ys, *linfit(xs_h, ys)[:3]))
                S["events_in_hit_fit"] = len(ys)
        T.append("## Event time against counts (linear fit, CPU-s per event = a x count + b)\n\n" + md_table(
            ["Count", "Sample", "Events", "a (s per unit)", "b (s)", "R squared", "RMS residual / mean"], fits))
        fig, axes = plt.subplots(1, len(panels), figsize=(3.4 * len(panels), 3.3))
        for ax, (label, x, yv, slope, icpt, r2) in zip(axes, panels):
            ax.scatter(x, yv, s=9, color=BLUE, alpha=0.6, linewidths=0)
            xx = [min(x), max(x)]
            ax.plot(xx, [icpt + slope * v for v in xx], color=ORANGE, linewidth=2)
            setup_axes(ax)
            ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(4))
            ax.ticklabel_format(axis="x", style="sci", scilimits=(-3, 4))
            ax.set_xlabel(label + " per event", color=GREY, fontsize=9)
            ax.set_title("R squared = %.2f" % r2, loc="left", fontsize=9, color=INK)
        axes[0].set_ylabel("CPU seconds per event", color=GREY, fontsize=9)
        fig.tight_layout()
        fig.savefig(os.path.join(img, "event_time_scaling.png"), dpi=150)
        plt.close(fig)

    # ---- thread scaling
    ts = load(a.dirs, "thread_scaling.json")
    if ts:
        pts = [p for p in ts["points"] if p["ok"]]
        base = pts[0]["events_per_hour_loop"] / pts[0]["threads"]
        base_cpu = pts[0]["thread_cpu_s_per_event"]
        rows = []
        for p in pts:
            p["long_run"] = long_run_rate(a.dirs, "threads", [p["worker"]])
        lr1 = pts[0]["long_run"]
        for p in pts:
            rows.append([p["threads"], p["events"], fmt(p["events_per_hour_loop"], 0),
                         "%.2f" % (p["events_per_hour_loop"] / (base * p["threads"])),
                         fmt(p["long_run"], 0) if p["long_run"] else "",
                         "%.2f" % (p["long_run"] / (lr1 * p["threads"])) if p["long_run"] and lr1 else "",
                         fmt(p["thread_cpu_s_per_event"], 2),
                         "%.2f" % p["utilisation"], fmt(p["peak_rss_mb"] / 1024.0, 2),
                         fmt(p["worker"]["init_and_exit_wall_s"], 0)])
        T.append("## Thread scaling, one process\n\n" + md_table(
            ["Threads", "Events", "Events per hour (event loop, measured)", "Efficiency, measured",
             "Events per hour with the tail removed (estimate)", "Efficiency with the tail removed", "Thread CPU-s per event",
             "Thread utilisation", "Peak RSS (GiB)", "Start-up and exit (s)"], rows))
        S["thread_scaling"] = {str(p["threads"]): p["events_per_hour_loop"] for p in pts}
        S["thread_scaling_long_run"] = {str(p["threads"]): round(p["long_run"], 1) for p in pts if p["long_run"]}
        S["thread_cpu_s_per_event"] = {str(p["threads"]): p["thread_cpu_s_per_event"] for p in pts}
        S["thread_utilisation"] = {str(p["threads"]): p["utilisation"] for p in pts}
        S["rss_gb_by_threads"] = {str(p["threads"]): round(p["peak_rss_mb"] / 1024.0, 2) for p in pts}
        fig, ax = plt.subplots(figsize=(6.4, 4.0))
        x = [p["threads"] for p in pts]
        ax.plot(x, [base * v for v in x], color=GREY, linewidth=1.2, linestyle="--", label="linear in threads")
        ax.plot(x, [p["events_per_hour_loop"] for p in pts], color=BLUE, linewidth=2, marker="o", markersize=6,
                label="measured over the event loop")
        if all(p["long_run"] for p in pts):
            ax.plot(x, [p["long_run"] for p in pts], color=ORANGE, linewidth=2, marker="s", markersize=6,
                    label="without the end-of-run tail")
        ax.set_xscale("log", base=2)
        ax.set_yscale("log", base=2)
        ax.set_xticks(x)
        ax.set_xticklabels([str(v) for v in x])
        setup_axes(ax)
        ax.set_xlabel("Threads in one ddsim process", color=GREY, fontsize=9)
        ax.set_ylabel("Events per hour", color=GREY, fontsize=9)
        ax.legend(frameon=False, fontsize=9, loc="upper left", labelcolor=INK)
        ax.set_title("Thread scaling of stock ddsim, golden unit", loc="left", fontsize=11, color=INK)
        fig.tight_layout()
        fig.savefig(os.path.join(img, "thread_scaling.png"), dpi=150)
        plt.close(fig)

    # ---- packing
    pk = load(a.dirs, "packing.json")
    if pk:
        pts = [p for p in pk["points"] if p["pool"].get("all_ok")]
        failed = [p for p in pk["points"] if not p["pool"].get("all_ok")]
        pts.sort(key=lambda p: (-(p["procs"] * p["threads"]), p["procs"]))
        rows = []
        for p in pts:
            q = p["pool"]
            p["long_run"] = long_run_rate(a.dirs, "packing", p["workers"])
            rows.append(["%d x %d" % (p["procs"], p["threads"]), p["procs"] * p["threads"], p["events_per_proc"],
                         fmt(q["events_per_node_hour_steady"], 0), fmt(p["long_run"], 0) if p["long_run"] else "",
                         fmt(q["events_per_node_hour_outer"], 0),
                         fmt(q["events_per_node_hour_at_production_run_length"], 0), fmt(q["cpu_s_per_event_loop"], 2),
                         fmt(q["mean_init_and_exit_wall_s"], 0), fmt(q["max_worker_peak_rss_mb"] / 1024.0, 2),
                         fmt(q["peak_sum_worker_rss_gb"], 0)])
        T.append("## Packing: processes x threads on one node, 1,024 events\n\n" + md_table(
            ["Layout", "Threads in total", "Events per process", "Events per node-hour (event loop)",
             "Without the end-of-run tail", "First start to last exit (outer)",
             "At production run length", "CPU-s per event", "Start-up and exit (s)", "Peak RSS per worker (GiB)",
             "Peak RSS, node (GiB)"], rows))
        if failed:
            T.append("Layouts that did not complete: " + ", ".join("%d x %d" % (p["procs"], p["threads"]) for p in failed) + "\n")
        if pts:
            best = max(pts, key=lambda p: p["pool"]["events_per_node_hour_steady"])
            S["best_packing"] = {"layout": "%dx%d" % (best["procs"], best["threads"]),
                                 "events_per_node_hour_steady": best["pool"]["events_per_node_hour_steady"],
                                 "at_production_run_length": best["pool"]["events_per_node_hour_at_production_run_length"],
                                 "peak_node_rss_gb": best["pool"]["peak_sum_worker_rss_gb"]}
            S["packing"] = {"%dx%d" % (p["procs"], p["threads"]): p["pool"]["events_per_node_hour_steady"] for p in pts}
            S["packing_long_run"] = {"%dx%d" % (p["procs"], p["threads"]): round(p["long_run"], 1) for p in pts if p["long_run"]}
            S["packing_rss_gb"] = {"%dx%d" % (p["procs"], p["threads"]): p["pool"]["peak_sum_worker_rss_gb"] for p in pts}
            fig, ax = plt.subplots(figsize=(7.2, 0.36 * len(pts) + 1.3))
            order = pts[::-1]
            vals = [p["pool"]["events_per_node_hour_steady"] for p in order]
            cols = [BLUE if p["procs"] * p["threads"] > 128 else AQUA for p in order]
            ax.barh(["%d x %d" % (p["procs"], p["threads"]) for p in order], vals, color=cols, height=0.62)
            for i, v in enumerate(vals):
                ax.text(v + max(vals) * 0.01, i, "{:,.0f}".format(v), va="center", fontsize=9, color=INK)
            setup_axes(ax)
            ax.grid(axis="y", visible=False)
            ax.set_xlim(0, max(vals) * 1.14)
            ax.set_xlabel("Events per node-hour over the event loop", color=GREY, fontsize=9)
            ax.set_title("Processes x threads on one node (blue: 256 threads, green: 128 threads)", loc="left",
                         fontsize=10, color=INK)
            fig.tight_layout()
            fig.savefig(os.path.join(img, "packing.png"), dpi=150)
            plt.close(fig)

    # ---- memory series
    mem = load(a.dirs, "memory_16x8.json")
    if mem and mem["pool"].get("rss_series"):
        ser = mem["pool"]["rss_series"]
        fig, ax = plt.subplots(figsize=(6.4, 3.6))
        ax.plot([s[0] for s in ser], [s[1] / 1048576.0 for s in ser], color=BLUE, linewidth=2)
        ax.plot([s[0] for s in ser], [16 * s[3] / 1048576.0 for s in ser], color=ORANGE, linewidth=2)
        setup_axes(ax)
        ax.set_xlabel("Seconds since start", color=GREY, fontsize=9)
        ax.set_ylabel("Resident memory (GiB)", color=GREY, fontsize=9)
        ax.text(ser[-1][0], ser[-1][1] / 1048576.0, " sum of 16 workers", fontsize=9, color=INK, va="top", ha="right")
        ax.text(ser[len(ser) // 2][0], 16 * ser[len(ser) // 2][3] / 1048576.0, "16 x largest worker", fontsize=9,
                color=INK, va="bottom")
        ax.set_title("Resident memory, 16 processes x 8 threads", loc="left", fontsize=11, color=INK)
        fig.tight_layout()
        fig.savefig(os.path.join(img, "memory_16x8.png"), dpi=150)
        plt.close(fig)
        S["memory_run"] = {k: mem["pool"][k] for k in ("peak_sum_worker_rss_gb", "peak_node_used_gb", "node_used_before_gb",
                                                       "max_worker_peak_rss_mb", "mean_worker_peak_rss_mb")}

    # ---- output size
    osz = load(a.dirs, "output_size.json")
    if osz:
        T.append("## Output bytes per event by collection (compressed, on disk)\n\n" + md_table(
            ["Collection", "Type", "kB per event", "Share", "Uncompressed kB per event"],
            [[r["collection"], r["type"], fmt(r["compressed_kb_per_event"], 1), "%.1f%%" % (100 * r["share"]),
              fmt(r["uncompressed_kb_per_event"], 1)] for r in osz["by_collection"]]) +
            "\nTotal: %.2f MB per event on disk, %d events, %d duplicate entries.\n" % (
                osz["file_mb_per_distinct_event"], osz["distinct_events"], osz["duplicate_entries"]))
        T.append("### By type\n\n" + md_table(["Type", "kB per event"], [[k, fmt(v, 1)] for k, v in
                                               sorted(osz["by_type_kb_per_event"].items(), key=lambda kv: -kv[1])]))
        S["output_mb_per_event_disk"] = osz["file_mb_per_distinct_event"]
        S["output_by_type_kb"] = osz["by_type_kb_per_event"]

    # ---- single particles and geantinos
    sp = load(a.dirs, "single_particle.json")
    if sp:
        ratio = S.get("profiler_overhead_ratio") or 1.0
        rows = []
        for p in sp["points"]:
            if not p["ok"]:
                continue
            top = p["by_subdetector"][0]
            rows.append([p["particle"], fmt(p["energy_gev"], 0), p["events"], fmt(p["cpu_s_per_event"], 4),
                         fmt(1000 * p["cpu_s_per_gev"], 2), fmt(p["steps_per_event"], 0), fmt(p["tracks_per_event"], 0),
                         "%s (%.0f%%)" % (top["subdetector"], 100 * top["time_share"])])
        T.append("## Single particles (flat in eta between -3 and 3, with the step profiler)\n\n" + md_table(
            ["Particle", "Energy (GeV)", "Events", "CPU-s per event", "CPU-ms per GeV", "Steps per event", "Tracks per event",
             "Largest subdetector"], rows))
        S["single_particle_ms_per_gev"] = {"%s@%g" % (p["particle"], p["energy_gev"]): round(1000 * p["cpu_s_per_gev"], 2)
                                           for p in sp["points"] if p["ok"]}
    ge = load(a.dirs, "geantino.json")
    if ge:
        rows = []
        for name, p in ge["points"].items():
            if "cpu_ns_per_step" in p:
                top = ", ".join("%s %.0f%%" % (r["subdetector"], 100 * r["step_share"]) for r in p["by_subdetector"][:3])
                rows.append([name, p["particles"], fmt(p["steps_per_particle"], 1), fmt(p["cpu_us_per_particle"], 1),
                             fmt(p["cpu_ns_per_step"], 0),
                             "x%.3f" % (p["profiled_cpu_us_per_particle"] / p["cpu_us_per_particle"]), top])
        T.append("## Geometry only: geantinos at 10 GeV, flat in eta between -3 and 3\n\n" + md_table(
            ["Particle", "Particles", "Steps per particle", "CPU microseconds per particle", "ns per step",
             "Profiler slow-down", "Steps by subdetector"], rows))
        S["geantino"] = {k: {kk: v.get(kk) for kk in ("steps_per_particle", "cpu_us_per_particle", "cpu_ns_per_step")}
                         for k, v in ge["points"].items()}

    # ---- reproducibility and gate
    rp = load(a.dirs, "reproducibility.json")
    rows = []
    if rp:
        for name, c in rp.get("comparisons", {}).items():
            rows.append([name.replace("_", " "), " vs ".join(c["runs"]), c["events_compared"], c["events_differing"],
                         "yes" if c["identical"] else "no"])
        S["reproducibility"] = {k: v["identical"] for k, v in rp.get("comparisons", {}).items()}
    for name, fn in (("16 x 8 repeat 1 vs repeat 2", "bitwise_rep1_vs_rep2.json"), ("16 x 8 repeat 1 vs repeat 3", "bitwise_rep1_vs_rep3.json"),
                     ("image build vs Geant4 from source", "bitwise_stock_vs_g4src.json"),
                     ("image build vs Geant4 and DD4hep from source", "bitwise_stock_vs_dd4hepsrc.json")):
        c = load(a.dirs, fn)
        if c:
            rows.append([name, "", c["events_compared"], c["events_differing"], "yes" if c["identical"] else "no"])
            S.setdefault("bitwise", {})[fn] = c["identical"]
    if rows:
        T.append("## Bit identity with fixed seeds\n\n" + md_table(
            ["Comparison", "Runs", "Events compared", "Events differing", "Bit-identical"], rows))
    eq = load(a.dirs, "equivalence_seed1001_vs_seed2002.json")
    if eq:
        rows = [[q["quantity"], "primary" if q.get("primary") else "secondary", "%.5g" % q["mean_reference"], "%+.3f%%" % (100 * q["relative_difference"]),
                 "%+.3f%% to %+.3f%%" % (100 * q["ci90"][0], 100 * q["ci90"][1]), q["verdict"],
                 "%.3f%%" % (100 * q["resolvable_margin_at_80pct_power"]), fmt(q["events_needed_for_margin"])]
                for q in eq["quantities"]]
        T.append("## Equivalence report, stock seed 1001 against stock seed 2002 (%d events, paired)\n\nVerdict of the gate: %s.\n\n" % (
            eq["events_reference"], eq["overall"]) + md_table(
            ["Quantity", "Set", "Reference mean", "Relative difference", "90% interval", "Verdict", "Resolvable margin (80% power)",
             "Events needed for 0.1%"], rows))
        S["equivalence_seed_floor"] = {"overall": eq["overall"], "events": eq["events_reference"],
                                      "events_needed": {q["quantity"]: q["events_needed_for_margin"] for q in eq["quantities"]
                                                        if q.get("primary")}}

    # ---- perf
    pf = load(a.dirs, "perf.json")
    if pf:
        T.append("## Function-level profile (perf, self time, event loop only)\n\n" + md_table(
            ["Category", "Share of cycles"], [[r["category"], "%.1f%%" % r["percent"]] for r in pf["by_category"]]))
        T.append("### Largest classes and libraries\n\n" + md_table(
            ["Class or library", "Category", "Share of cycles"],
            [[r["class_or_dso"], r["category"], "%.2f%%" % r["percent"]] for r in pf["by_class"][:30]]))
        S["perf_by_category"] = {r["category"]: r["percent"] for r in pf["by_category"]}
        rows = [{"time_share": r["percent"] / 100.0, "name": r["category"]} for r in pf["by_category"]]
        barh(plt, rows, "name", lambda r: r["name"], "Cycles by category, perf self time", os.path.join(img, "perf_categories.png"),
             n=16, xlabel="Share of user-space cycles in the event loop (%)")

    # ---- generation
    gen = load(a.dirs, "generation.json")
    if gen:
        ph = gen["phases"]
        T.append("## Event generation\n\n" + md_table(
            ["Events requested", "Events out", "Wall (s)", "Node-ms per event", "Events per node-hour", "CPU-s per event",
             "Matrix elements: wall (s), utilisation", "Shower: wall (s), utilisation", "Job", "Host"],
            [[fmt(gen["events_requested"]), fmt(gen["events_out"]), fmt(gen["wall_s"], 0), fmt(gen.get("node_ms_per_event"), 1),
              fmt(gen.get("events_per_node_hour"), 0), fmt(gen.get("cpu_s_per_event"), 2),
              "%s, %.2f" % (fmt(ph["matrix_elements"]["wall_s"], 0), ph["matrix_elements"]["utilisation"] or 0),
              "%s, %.3f" % (fmt(ph["shower"]["wall_s"], 0), ph["shower"]["utilisation"] or 0), gen["slurm_job_id"], gen["host"]]]))
        S["generation"] = {k: gen.get(k) for k in ("events_requested", "events_out", "wall_s", "node_ms_per_event",
                                                   "events_per_node_hour", "cpu_s_per_event", "phases", "slurm_job_id")}

        samples = None
        for d in reversed(a.dirs):
            sp_path = os.path.join(d, "generation_cpu_samples.txt")
            if os.path.exists(sp_path):
                samples = []
                with open(sp_path) as f:
                    for line in f:
                        q = line.split()
                        if len(q) > 8:
                            v = [int(x) for x in q[2:10]]
                            samples.append((float(q[0]), (v[0] + v[1] + v[2] + v[5] + v[6]) / float(os.sysconf("SC_CLK_TCK"))))
                break
        if samples and len(samples) > 24:
            xs, ys = [], []
            for i in range(0, len(samples) - 12, 12):  # one-minute bins
                (t_a, c_a), (t_b, c_b) = samples[i], samples[i + 12]
                xs.append((t_a - samples[0][0]) / 60.0)
                ys.append((c_b - c_a) / (t_b - t_a))
            fig, ax = plt.subplots(figsize=(6.4, 3.6))
            ax.step(xs, ys, where="post", color=BLUE, linewidth=2)
            ax.set_yscale("log", base=2)
            ax.axhline(gen["logical_cpus"], color=GREY, linewidth=1.2, linestyle="--")
            ax.text(xs[-1], gen["logical_cpus"], "hardware threads of the node ", ha="right", va="bottom", fontsize=9, color=GREY)
            setup_axes(ax)
            ax.set_xlabel("Minutes since the start of generate_events", color=GREY, fontsize=9)
            ax.set_ylabel("Busy hardware threads", color=GREY, fontsize=9)
            ax.set_title("Node use during one MadGraph generation run", loc="left", fontsize=11, color=INK)
            fig.tight_layout()
            fig.savefig(os.path.join(img, "generation_utilisation.png"), dpi=150)
            plt.close(fig)

    with open(os.path.join(a.out, "tables.md"), "w") as f:
        f.write("\n".join(T))
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(S, f, indent=1)
    print(json.dumps(S, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
