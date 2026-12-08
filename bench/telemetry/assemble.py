#!/usr/bin/env python3
"""Assemble the telemetry of the golden unit into one file, geant5-telemetry/1, and plot it.

  stack/run_in_image.sh python3 bench/telemetry/assemble.py \\
      --job-dir runs/telemetry/<job id> --baseline results/baseline-2026-12-08 \\
      --out results/telemetry-<date>/telemetry.json --img docs/benchmarks/img

Inputs: the result directory of bench/jobs/telemetry_job.sh (call trees, counters,
allocation counts, single particles, full-node counters) and, from the baseline campaign,
the per-event table of the cost map (job 62875347) and the per-event memory of the long run
(job 62876519). The layout of the output is described in bench/telemetry/schema.json and
in docs/benchmarks/telemetry.md. Needs numpy and matplotlib (G5_PYDEPS).
"""
import argparse
import collections
import glob
import json
import math
import os
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import counters  # noqa: E402

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GREY = "#b8b8b8"
TEXT = "#191919"
TEXT2 = "#666666"

# Phases folded for the stacked bars: seven groups and the rest.
PHASE_GROUPS = [
    ("GPIL (step length)", ["step: GPIL (step length)"]),
    ("AlongStepDoIt", ["step: AlongStepDoIt"]),
    ("PostStepDoIt", ["step: PostStepDoIt"]),
    ("sensitive detector and hits", ["step: sensitive detector and hits"]),
    ("user stepping action", ["step: user stepping action"]),
    ("track set-up, end, user actions", ["track: set-up", "track: end", "track: user tracking actions", "track: other"]),
    ("stepping kernel, other", ["step: other", "step: AtRestDoIt"]),
]


def load(path):
    with open(path) as f:
        return json.load(f)


def maybe(path):
    return load(path) if os.path.exists(path) else None


def rnd(x, n=4):
    return None if x is None else round(x, n)


# ----------------------------------------------------------------------------- fits

def fit_line(x, y):
    """Least squares y = a + b x; returns a, b, se(b), R^2, rms residual."""
    import numpy as np
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    A = np.vstack([np.ones(n), x]).T
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ coef
    ss = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - float(np.sum(res ** 2)) / ss if ss > 0 else 1.0
    s2 = float(np.sum(res ** 2)) / max(1, n - 2)
    sxx = float(np.sum((x - x.mean()) ** 2))
    se_b = math.sqrt(s2 / sxx) if sxx > 0 else None
    return float(coef[0]), float(coef[1]), se_b, r2, math.sqrt(float(np.mean(res ** 2)))


def power_fit(x, y):
    """y = A x^k, fitted as a line in log-log; scatter is the rms of the log residual."""
    pts = [(a, b) for a, b in zip(x, y) if a > 0 and b > 0]
    lx = [math.log(a) for a, _ in pts]
    ly = [math.log(b) for _, b in pts]
    a, k, se, r2, rms = fit_line(lx, ly)
    return {"model": "y = A * x^k", "A": a and math.exp(a), "k": round(k, 4), "k_stderr": rnd(se, 4),
            "r2_log": round(r2, 4), "rms_log_residual": round(rms, 4), "points": len(pts)}


def linear_fit(x, y):
    import numpy as np
    a, b, se, r2, rms = fit_line(x, y)
    return {"model": "y = a + b * x", "a": a, "b": b, "b_stderr": se, "r2": round(r2, 4),
            "rms_residual_over_mean": round(rms / float(np.mean(y)), 4), "points": len(x)}


# ----------------------------------------------------------------------------- sections

def timing(job):
    """Event-loop CPU of the 1-thread runs on the same 16 events; ratios to stock."""
    out = {}
    for d in sorted(glob.glob(os.path.join(job, "*", "bench.json"))):
        name = os.path.basename(os.path.dirname(d))
        b = load(d)
        if not b.get("events"):
            continue
        evs = sorted(b["events"], key=lambda e: e["event"])
        out[name] = {"events": len(evs), "threads": len({e["thread"] for e in evs}),
                     "loop_cpu_s": round(b["event_loop_process_cpu_s"], 3),
                     "event_cpu_s": [round(e["cpu_s"], 4) for e in evs],
                     "event_cpu_s_sum": round(sum(e["cpu_s"] for e in evs), 3),
                     "loop_wall_s": round(b["event_loop_wall_s"], 3)}
    return out


def ratio(t, a, b):
    """Ratio of event CPU time, b over a, paired by event: sum ratio and spread of per-event ratios."""
    if a not in t or b not in t or t[a]["threads"] != 1 or t[b]["threads"] != 1:
        return None
    ea, eb = t[a]["event_cpu_s"], t[b]["event_cpu_s"]
    if len(ea) != len(eb):
        return None
    per = [y / x for x, y in zip(ea, eb) if x > 0]
    m = sum(per) / len(per)
    sd = math.sqrt(sum((r - m) ** 2 for r in per) / max(1, len(per) - 1))
    return {"numerator": b, "denominator": a, "ratio_of_sums": round(sum(eb) / sum(ea), 4),
            "mean_per_event_ratio": round(m, 4), "sd_per_event_ratio": round(sd, 4),
            "stderr_mean": round(sd / math.sqrt(len(per)), 4), "events": len(per)}


def bit_identity(job):
    out = {}
    for f in sorted(glob.glob(os.path.join(job, "*", "bitwise_vs_reference.json"))):
        name = os.path.basename(os.path.dirname(f))
        b = load(f)
        out[name] = {"identical": b.get("identical"), "events_compared": b.get("events_compared"),
                     "events_differing": b.get("events_differing")}
    return out


def derive(c, inst=None, cyc=None):
    """Rates per kilo-instruction and ratios from raw counts (keys as perf prints them)."""
    def g(*names):
        for n in names:
            for k, v in c.items():
                if k.split(":")[0] == n:
                    return v
        return None
    ins = inst if inst is not None else g("instructions")
    cy = cyc if cyc is not None else g("cycles")
    d = {}
    if ins and cy:
        d["ipc"] = ins / cy
    tc = g("task-clock")
    if cy and tc:
        d["ghz_user_cycles_per_task_clock"] = cy / (tc * 1e6)
    pki = lambda n: (1000.0 * n / ins) if (n is not None and ins) else None  # noqa: E731
    for name, keys in [("branch_mpki", ["branch-misses"]), ("branches_pki", ["branches"]),
                       ("l1d_loads_pki", ["L1-dcache-loads"]), ("l1d_mpki", ["L1-dcache-load-misses"]),
                       ("l2_demand_miss_pki", ["l2_cache_req_stat.ic_dc_miss_in_l2"]),
                       ("l2_demand_hit_pki", ["l2_cache_req_stat.ic_dc_hit_in_l2"]),
                       ("fills_from_l2_pki", ["ls_dmnd_fills_from_sys.lcl_l2"]),
                       ("fills_from_own_l3_pki", ["ls_dmnd_fills_from_sys.int_cache"]),
                       ("fills_from_other_ccx_pki", ["ls_dmnd_fills_from_sys.ext_cache_local"]),
                       ("fills_from_other_socket_cache_pki", ["ls_dmnd_fills_from_sys.ext_cache_remote"]),
                       ("fills_from_local_dram_pki", ["ls_dmnd_fills_from_sys.mem_io_local"]),
                       ("fills_from_remote_dram_pki", ["ls_dmnd_fills_from_sys.mem_io_remote"]),
                       ("l1i_mpki", ["L1-icache-load-misses"]), ("dtlb_l1_mpki", ["ls_l1_d_tlb_miss.all"]),
                       ("dtlb_l2_mpki", ["dTLB-load-misses"]), ("itlb_l2_mpki", ["iTLB-load-misses"]),
                       ("op_cache_mpki", ["op_cache_hit_miss.op_cache_miss"])]:
        v = pki(g(*keys))
        if v is not None:
            d[name] = v
    for name, key in [("retire_token_stall_per_cycle", "de_dis_dispatch_token_stalls2.retire_token_stall"),
                      ("load_queue_stall_per_cycle", "de_dis_dispatch_token_stalls1.load_queue_rsrc_stall"),
                      ("store_queue_stall_per_cycle", "de_dis_dispatch_token_stalls1.store_queue_rsrc_stall"),
                      ("uop_queue_empty_per_cycle", "de_dis_uop_queue_empty_di0"),
                      ("fetch_stall_per_cycle", "ic_fetch_stall.ic_stall_any")]:
        v = g(key)
        if v is not None and cy:
            d[name] = v / cy
    ops = g("ex_ret_ops")
    if ops and ins:
        d["ops_per_instruction"] = ops / ins
    if "branch_mpki" in d and "branches_pki" in d and d["branches_pki"]:
        d["branch_miss_ratio"] = d["branch_mpki"] / d["branches_pki"]
    return {k: round(v, 4) for k, v in d.items()}


def boundness(dv):
    """Cycle budget per kilo-instruction, with stated latencies (Zen 3, approximate):
    branch miss 15 cycles; demand fill from L2 12, from own L3 46, from another CCX 120,
    from DRAM 300. Overlap between misses is ignored, so the memory terms are upper bounds."""
    if "ipc" not in dv:
        return None
    cpki = 1000.0 / dv["ipc"]
    lat = {"branch_mpki": 15, "fills_from_l2_pki": 12, "fills_from_own_l3_pki": 46,
           "fills_from_other_ccx_pki": 120, "fills_from_other_socket_cache_pki": 200,
           "fills_from_local_dram_pki": 300, "fills_from_remote_dram_pki": 400}
    parts = {k: dv.get(k, 0.0) * v for k, v in lat.items() if k in dv}
    br = parts.get("branch_mpki", 0.0)
    mem = sum(v for k, v in parts.items() if k != "branch_mpki")
    return {"cycles_per_kilo_instruction": round(cpki, 1),
            "latencies_assumed_cycles": lat,
            "branch_miss_cycles_share_estimate": round(br / cpki, 3),
            "data_miss_cycles_share_upper_bound": round(mem / cpki, 3),
            "terms_cycles_per_kilo_instruction": {k: round(v, 1) for k, v in parts.items()},
            "note": "penalty x rate over cycles; memory terms assume no overlap of misses, so they are upper bounds"}


def counters_section(job):
    single = {}
    raw = {}
    for name in ["stat_core", "stat_l1", "stat_l2", "stat_tlb", "stat_stall"]:
        d = os.path.join(job, name)
        if not glob.glob(os.path.join(d, "stat.csv*")):
            continue
        lo, hi = counters.window(os.path.join(d, "bench.json"))
        with open(os.path.join(d, "start_monotonic.txt")) as f:
            start = float(f.read())
        tot = counters.stat_totals(os.path.join(d, "stat.csv"), start, lo, hi)
        raw[name] = {k: round(v) for k, v in tot.items()}
        # every pass has its own task-clock; only the one of stat_core goes with its cycles
        single.update({k: v for k, v in tot.items() if not k.startswith("task-clock") or name == "stat_core"})
    core = raw.get("stat_core", {})
    ins = next((v for k, v in core.items() if k.startswith("instructions")), None)
    cyc = next((v for k, v in core.items() if k.startswith("cycles")), None)
    out = {"single_thread": {"passes": raw, "derived": derive(single, ins, cyc),
                             "note": "five runs of the same 16 events with one thread, one counter set each; "
                                     "instructions of pass stat_core normalise all passes; one-thread runs of the image build "
                                     "reproduce bit for bit (stock, stock_rep, malloc), the counter passes themselves were not fingerprinted"}}
    out["single_thread"]["boundness"] = boundness(out["single_thread"]["derived"])
    node = {}
    for p in ("a", "b"):
        d = os.path.join(job, "node_16x8_" + p)
        if not glob.glob(os.path.join(d, "stat.csv*")):
            continue
        files = sorted(glob.glob(os.path.join(d, "plugin", "*.json")))
        lo, hi = counters.window(files, many=True)
        with open(os.path.join(d, "start_monotonic.txt")) as f:
            start = float(f.read())
        tot = counters.stat_totals(os.path.join(d, "stat.csv"), start, lo, hi)
        node[p] = {"window_s": round(hi - lo, 1), "counts": {k: round(v) for k, v in tot.items()}}
    if node:
        a = node.get("a", {}).get("counts", {})
        b = node.get("b", {}).get("counts", {})
        ia = next((v for k, v in a.items() if k.startswith("instructions")), None)
        ca = next((v for k, v in a.items() if k.startswith("cycles")), None)
        da = derive(a)
        # pass b has no instruction count; scale by the ratio of task-clock of the two passes
        tca = next((v for k, v in a.items() if k.startswith("task-clock")), None)
        tcb = next((v for k, v in b.items() if k.startswith("task-clock")), None)
        db = {}
        if ia and tca and tcb:
            ib = ia * tcb / tca
            db = derive(b, ib, ca * tcb / tca if ca else None)
            db.pop("ipc", None)
        merged = dict(da)
        merged.update({k: v for k, v in db.items() if k not in merged})
        out["full_node_16x8"] = {"passes": node, "derived": merged, "boundness": boundness(merged),
                                 "note": "all 128 threads of the production layout, counted together inside the "
                                         "window in which every worker was in its event loop; pass b is "
                                         "normalised with the instructions of pass a scaled by task-clock"}
    by_cat = []
    ipc = maybe(os.path.join(job, "rec_ipc", "by_category.json"))
    miss = maybe(os.path.join(job, "rec_miss", "by_category.json"))
    if ipc:
        mi = {r["category"]: r["counts"] for r in (miss or {}).get("by_category", [])}
        tot_cyc = sum(r["counts"].get("cycles:u", 0) for r in ipc["by_category"]) or 1
        for r in ipc["by_category"]:
            c = r["counts"]
            cy, ins_c = c.get("cycles:u", 0), c.get("instructions:u", 0)
            if cy < 0.002 * tot_cyc:
                continue
            row = {"category": r["category"], "cycles_share": round(cy / tot_cyc, 4),
                   "ipc": round(ins_c / cy, 3) if cy else None}
            # perf prints some events without their ":u" modifier (L1-dcache-*); match on the bare name
            m = {k.split(":")[0]: v for k, v in mi.get(r["category"], {}).items()}
            if ins_c:
                for ev, key in [("branch-misses", "branch_mpki"), ("L1-dcache-load-misses", "l1d_mpki"),
                                ("l2_cache_req_stat.ic_dc_miss_in_l2", "l2_demand_miss_pki"),
                                ("ls_dmnd_fills_from_sys.mem_io_local", "fills_from_local_dram_pki")]:
                    if ev in m:
                        row[key] = round(1000.0 * m[ev] / ins_c, 3)
            by_cat.append(row)
        out["by_category"] = sorted(by_cat, key=lambda r: -r["cycles_share"])
        out["by_category_note"] = ("sampled with perf record -F 499 per event on two more runs of the same events "
                                   "(stock build); counts are sums of sample periods; skid moves an event a few "
                                   "instructions, and near function boundaries into another category; that error is "
                                   "not measured and is a limit of this split")
        tf = sorted(ipc.get("by_function", []), key=lambda r: -r["counts"].get("cycles:u", 0))[:30]
        out["by_function"] = [{"function": r["function"], "dso": r["dso"], "category": r["category"],
                               "cycles_share": round(r["counts"].get("cycles:u", 0) / tot_cyc, 4),
                               "ipc": round(r["counts"].get("instructions:u", 0) / r["counts"]["cycles:u"], 3)
                               if r["counts"].get("cycles:u") else None} for r in tf]
    return out


def phase_section(ct, ct_notag, ct_mt):
    def fold(phases):
        m = {p["phase"]: p["share"] for p in phases}
        return m

    out = {"definition": "deepest marker frame on the stack decides the phase; rules in bench/telemetry/calltree.py",
           "overall": ct_notag["phases"] if ct_notag else ct["phases"],
           "overall_source": "run without the step context actions (fullfp_cg)" if ct_notag else "fullfp_cg_tag",
           "components": (ct_notag or ct)["phase_components"][:80],
           "phase_leaf_categories": (ct_notag or ct)["phase_leaf_categories"][:120],
           "with_context_run": ct["phases"]}
    if ct.get("by_particle"):
        out["by_particle"] = ct["by_particle"]
        out["by_subdetector"] = ct["by_subdetector"]
        out["by_particle_subdetector"] = ct["by_particle_subdetector"]
        out["context_note"] = ct.get("context_note")
    if ct_mt:
        out["four_threads"] = {"phases": ct_mt["phases"], "by_particle": ct_mt.get("by_particle", [])[:12],
                               "anchored_share": ct_mt["anchored_share"], "samples_in_event_loop": ct_mt["samples_in_event_loop"]}
    return out


def ttbar_scaling(baseline):
    cm = load(os.path.join(baseline, "62875347", "costmap.json"))["costmap"]
    prof, plain = cm["events"], cm["events_plain"]
    rows = []
    for p, q in zip(prof, plain):
        if q["primaries"] != p["primaries"]:
            continue
        rows.append({"primaries": p["primaries"], "tracks": p["tracks"], "steps": p["steps"],
                     "edep_gev": p["edep_gev"], "cpu_s": q["cpu_s"], "cpu_s_profiled": p["cpu_s"],
                     "rss_mb": q["rss_mb"]})
    y = [r["cpu_s"] for r in rows]
    fits = {}
    for k in ("primaries", "tracks", "steps", "edep_gev"):
        x = [r[k] for r in rows]
        fits[k] = {"power": power_fit(x, y), "linear": linear_fit(x, y)}
    return {"source": "results/baseline-2026-12-08/62875347/costmap.json: counts from the profiled run, CPU time "
                      "from the paired run of the same events without the step profiler",
            "events": len(rows), "fits": fits, "per_event": rows}


def single_particle(job, baseline):
    plain = maybe(os.path.join(job, "single_particle_plain.json"))
    prof = maybe(os.path.join(job, "single_particle_profiled.json"))
    if not plain:
        return None
    pp = {(p["particle"], p["energy_gev"]): p for p in (prof or {}).get("points", []) if p.get("ok")}
    pts = []
    for p in plain["points"]:
        if not p.get("ok"):
            continue
        q = pp.get((p["particle"], p["energy_gev"]), {})
        pts.append({"particle": p["particle"], "energy_gev": p["energy_gev"], "events": p["events"],
                    "cpu_s_per_event": p["cpu_s_per_event"], "cpu_ms_per_gev": round(1000 * p["cpu_s_per_gev"], 3),
                    "peak_rss_mb": p.get("peak_rss_mb"), "hwm_after_first_event_mb": p.get("hwm_after_first_event_mb"),
                    "hwm_at_end_mb": p.get("hwm_at_end_mb"),
                    "steps_per_event": q.get("steps_per_event"), "tracks_per_event": q.get("tracks_per_event"),
                    "cpu_s_per_event_profiled": q.get("cpu_s_per_event")})
    fits = {}
    for part in sorted({p["particle"] for p in pts}):
        sel = sorted([p for p in pts if p["particle"] == part], key=lambda p: p["energy_gev"])
        e = [p["energy_gev"] for p in sel]
        f = {"cpu_s_per_event": power_fit(e, [p["cpu_s_per_event"] for p in sel])}
        if all(p["steps_per_event"] for p in sel):
            f["steps_per_event"] = power_fit(e, [p["steps_per_event"] for p in sel])
            f["tracks_per_event"] = power_fit(e, [p["tracks_per_event"] for p in sel])
        if all(p["hwm_at_end_mb"] and p["hwm_after_first_event_mb"] for p in sel):
            f["hwm_growth_mb"] = [round(p["hwm_at_end_mb"] - p["hwm_after_first_event_mb"], 1) for p in sel]
        fits[part] = f
    return {"source": "bench.py single-particle, one process per point, one thread; particles from the origin, "
                      "eta uniform in [-3, 3]; events per point = 2000 GeV / energy",
            "points": pts, "fits": fits}


def rss_growth(baseline):
    tgz = os.path.join(baseline, "62876519", "plugin_files.tar.gz")
    workers = []
    with tarfile.open(tgz) as t:
        for m in t.getmembers():
            if not (m.name.startswith("plugin_longrun/") and m.name.endswith(".json")):
                continue
            d = json.load(t.extractfile(m))
            evs = d["events"]  # in the order the events finished
            hwm = [e["hwm_kb"] / 1048576.0 for e in evs]
            rss = [e["rss_kb"] / 1048576.0 for e in evs]
            marks = {}
            for n in (1, 8, 64, 128, 256, 512, 768, 1024):
                if n <= len(hwm):
                    marks[str(n)] = round(max(hwm[:n]), 3)
            workers.append({"worker": os.path.basename(m.name)[:-5], "events": len(evs), "hwm_gib_after_n_events": marks,
                            "final_rss_gib": round(rss[-1], 3), "hwm_series_gib": [round(x, 3) for x in hwm[::8]]})
    workers.sort(key=lambda w: w["worker"])
    grow = [w["hwm_gib_after_n_events"]["1024"] - w["hwm_gib_after_n_events"]["64"] for w in workers
            if "1024" in w["hwm_gib_after_n_events"]]
    late = [w["hwm_gib_after_n_events"]["1024"] - w["hwm_gib_after_n_events"]["512"] for w in workers
            if "1024" in w["hwm_gib_after_n_events"]]
    return {"source": "results/baseline-2026-12-08/62876519 (16 x 8, 1,024 events per process), per-event VmHWM "
                      "of each worker process",
            "workers": workers,
            "growth_64_to_1024_gib": {"mean": round(sum(grow) / len(grow), 3), "max": round(max(grow), 3)} if grow else None,
            "growth_512_to_1024_gib": {"mean": round(sum(late) / len(late), 3), "max": round(max(late), 3)} if late else None}


# ----------------------------------------------------------------------------- plots

def plots(t, img, flame_src):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#cccccc", "axes.labelcolor": TEXT,
                         "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": "#eeeeee"})
    os.makedirs(img, exist_ok=True)
    made = []

    def save(fig, name):
        p = os.path.join(img, name)
        fig.savefig(p, dpi=130, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        made.append(p)

    ph = t["phases"]
    # 1. phases overall
    rows = [r for r in ph["overall"] if r["share"] >= 0.002]
    fig, ax = plt.subplots(figsize=(7, 0.32 * len(rows) + 0.8))
    ax.barh([r["phase"] for r in rows][::-1], [100 * r["share"] for r in rows][::-1], color=PALETTE[0], height=0.7)
    for i, r in enumerate(rows[::-1]):
        ax.text(100 * r["share"] + 0.3, i, "%.1f%%" % (100 * r["share"]), va="center", color=TEXT, fontsize=8)
    ax.set_xlabel("share of event-loop samples (%)")
    ax.set_title("Where the event loop spends its cycles, by phase", loc="left", color=TEXT)
    save(fig, "telemetry_phases.png")

    # 2. components
    comps = [c for c in ph["components"] if c["share"] >= 0.006][:24]
    fig, ax = plt.subplots(figsize=(7.5, 0.3 * len(comps) + 0.8))
    labels = ["%s | %s" % (c["phase"].split(": ", 1)[-1], c["component"]) for c in comps]
    ax.barh(labels[::-1], [100 * c["share"] for c in comps][::-1], color=PALETTE[0], height=0.7)
    for i, c in enumerate(comps[::-1]):
        ax.text(100 * c["share"] + 0.2, i, "%.1f%%" % (100 * c["share"]), va="center", color=TEXT, fontsize=8)
    ax.set_xlabel("share of event-loop samples (%)")
    ax.set_title("Phase and component inside it", loc="left", color=TEXT)
    save(fig, "telemetry_components.png")

    # 3. stacked by particle and by subdetector
    def stacked(rows_in, title, name, n=8):
        rows_in = [r for r in rows_in if r["key"] != "no track"][:n]
        fig, ax = plt.subplots(figsize=(8, 0.42 * len(rows_in) + 1.4))
        keys = [r["key"] for r in rows_in][::-1]
        left = [0.0] * len(keys)
        for gi, (g, members) in enumerate(PHASE_GROUPS + [("rest", None)]):
            vals = []
            for r in rows_in[::-1]:
                if members is None:
                    used = {m for _g, ms in PHASE_GROUPS for m in ms}
                    v = sum(s for p, s in r["phases"].items() if p not in used)
                else:
                    v = sum(r["phases"].get(m, 0.0) for m in members)
                vals.append(100 * v * r["share"])
            ax.barh(keys, vals, left=left, color=PALETTE[gi] if members is not None else GREY, height=0.7,
                    edgecolor="white", linewidth=1, label=g)
            left = [a + b for a, b in zip(left, vals)]
        for i, r in enumerate(rows_in[::-1]):
            ax.text(left[i] + 0.3, i, "%.1f%%" % (100 * r["share"]), va="center", color=TEXT, fontsize=8)
        ax.set_xlabel("share of the samples inside tracks and events (%)")
        ax.set_title(title, loc="left", color=TEXT)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3, frameon=False, fontsize=8)
        save(fig, name)
    if ph.get("by_particle"):
        stacked(ph["by_particle"], "Phase split by particle type of the step", "telemetry_phase_by_particle.png")
        stacked(ph["by_subdetector"], "Phase split by subdetector of the step", "telemetry_phase_by_subdetector.png")

    # 4. counters by category
    bc = t["counters"].get("by_category", [])
    if bc:
        bc = [r for r in bc if r["cycles_share"] >= 0.01]
        cats = [r["category"] for r in bc][::-1]
        panels = [("ipc", "instructions per cycle"), ("branch_mpki", "branch misses per 1,000 instructions"),
                  ("l2_demand_miss_pki", "L2 demand misses per 1,000 instr."),
                  ("fills_from_local_dram_pki", "fills from DRAM per 1,000 instr.")]
        fig, axs = plt.subplots(1, 4, figsize=(13, 0.32 * len(cats) + 1.2), sharey=True)
        for ax, (k, lab) in zip(axs, panels):
            v = [r.get(k) or 0 for r in bc][::-1]
            ax.barh(cats, v, color=PALETTE[0], height=0.7)
            for i, x in enumerate(v):
                ax.text(x, i, " %.2f" % x, va="center", fontsize=7, color=TEXT)
            ax.set_title(lab, loc="left", fontsize=9, color=TEXT)
        fig.suptitle("Hardware counters by perf category (categories above 1% of cycles; one thread, stock build)",
                     x=0.01, ha="left", color=TEXT)
        save(fig, "telemetry_counters_by_category.png")

    # 5. ttbar scaling
    sc = t["scaling"]["ttbar"]
    fig, axs = plt.subplots(1, 4, figsize=(13, 3.2))
    for ax, k, lab in zip(axs, ["primaries", "tracks", "steps", "edep_gev"],
                          ["primary particles", "tracks", "steps", "deposited energy (GeV)"]):
        x = [r[k] for r in sc["per_event"]]
        y = [r["cpu_s"] for r in sc["per_event"]]
        ax.scatter(x, y, s=10, color=PALETTE[0], alpha=0.7, edgecolors="none")
        f = sc["fits"][k]["power"]
        xs = sorted(x)
        ax.plot([xs[0], xs[-1]], [f["A"] * xs[0] ** f["k"], f["A"] * xs[-1] ** f["k"]], color=TEXT, lw=1.5)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel(lab)
        ax.set_title("k = %.2f, log rms %.2f" % (f["k"], f["rms_log_residual"]), loc="left", fontsize=9, color=TEXT)
    axs[0].set_ylabel("CPU s per event, no profiler")
    fig.suptitle("ttbar events: CPU time against event counts, fit CPU = A x^k (128 events)", x=0.01, ha="left", color=TEXT)
    save(fig, "telemetry_scaling_ttbar.png")

    # 6. single particles
    sp = t["scaling"].get("single_particle")
    if sp:
        parts = sorted({p["particle"] for p in sp["points"]})
        panels = [("cpu_s_per_event", "CPU s per event"), ("steps_per_event", "steps per event"),
                  ("tracks_per_event", "tracks per event"), ("peak_rss_mb", "peak RSS of the process (MiB)")]
        fig, axs = plt.subplots(1, 4, figsize=(13, 3.3))
        for ax, (k, lab) in zip(axs, panels):
            for i, part in enumerate(parts):
                sel = sorted([p for p in sp["points"] if p["particle"] == part], key=lambda p: p["energy_gev"])
                if not all(p.get(k) for p in sel):
                    continue
                ax.plot([p["energy_gev"] for p in sel], [p[k] for p in sel], marker="o", ms=4, lw=2,
                        color=PALETTE[i], label=part)
            ax.set_xscale("log")
            if k != "peak_rss_mb":
                ax.set_yscale("log")
            ax.set_xlabel("energy (GeV)")
            ax.set_title(lab, loc="left", fontsize=9, color=TEXT)
        axs[0].legend(frameon=False, fontsize=8)
        fig.suptitle("Single particles: cost against energy", x=0.01, ha="left", color=TEXT)
        save(fig, "telemetry_scaling_single_particle.png")

    # 7. allocation sites
    al = t["memory"].get("allocation", {}).get("single_thread")
    if al:
        rows = al["by_site"][:15]
        fig, ax = plt.subplots(figsize=(8, 0.32 * len(rows) + 0.9))
        lab = [(r["function"] if len(r["function"]) < 60 else r["function"][:57] + "...") for r in rows][::-1]
        ax.barh(lab, [100 * r["share_of_calls"] for r in rows][::-1], color=PALETTE[0], height=0.7)
        for i, r in enumerate(rows[::-1]):
            ax.text(100 * r["share_of_calls"] + 0.2, i, "%.1f%%" % (100 * r["share_of_calls"]), va="center",
                    fontsize=8, color=TEXT)
        ax.set_xlabel("share of allocation calls in the event loop (%)")
        ax.set_title("Allocation sites: innermost frame outside the allocator", loc="left", color=TEXT)
        save(fig, "telemetry_alloc_sites.png")

    # 8. RSS growth
    rg = t["memory"]["rss_growth"]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    for w in rg["workers"]:
        s = w["hwm_series_gib"]
        ax.plot([8 * i + 1 for i in range(len(s))], s, color=PALETTE[0], lw=1, alpha=0.6)
    ax.set_xlabel("events finished by the worker process")
    ax.set_ylabel("peak RSS so far (GiB)")
    ax.set_title("Peak resident memory of the 16 workers of the long run (16 x 8)", loc="left", color=TEXT)
    save(fig, "telemetry_rss_growth.png")
    return made


# ----------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job-dir", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--img", required=True)
    ap.add_argument("--single-dir", help="directory with single_particle_*.json (default: --job-dir)")
    ap.add_argument("--date", default="2026-12-08")
    a = ap.parse_args()
    job = a.job_dir
    jobid = os.path.basename(os.path.normpath(job))
    ct = load(os.path.join(job, "fullfp_cg_tag", "calltree.json"))
    ct_notag = maybe(os.path.join(job, "fullfp_cg", "calltree.json"))
    ct_mt = maybe(os.path.join(job, "fullfp_cg_tag_mt4", "calltree.json"))
    tm = timing(job)
    flags = open(os.path.join(job, "build_flags.txt")).read().strip().splitlines() if os.path.exists(
        os.path.join(job, "build_flags.txt")) else []
    main_ct = ct_notag or ct
    t = {
        "schema": "geant5-telemetry/1",
        "date": a.date,
        "golden_unit": {"input": "ttbar_pu0_1024.hepmc3 (sha256 a38a3e5c...a310bf)", "events": 16, "first_event": 0,
                        "seed": 1001, "steering": "stack/ddsim_golden.py", "physics_list": "FTFP_BERT"},
        "provenance": {"slurm_job_id": jobid, "image": "ghcr.io/opendatadetector/sw:pr-9",
                       "image_digest": "sha256:d91907fa137af5321ea2d5cacd16e3dd13b6464f07b403cc24af4ec5b4dc0b1b",
                       "baseline_jobs": ["62875347", "62876519"], "cpu": "AMD EPYC 7763 (Zen 3), one run per CCX",
                       "frame_pointer_build": {"geant4": "11.3.2, stack/build_geant4.sh", "dd4hep": "a3fdbc43, stack/build_dd4hep.sh",
                                               "flags": flags}},
        "builds": {
            "bit_identity_vs_reference": bit_identity(job),
            "reference": "results/baseline-2026-12-08/62875347/fingerprint_stock_T1_first16.json (image build, 1 thread)",
            "event_loop_cpu": {k: {kk: v[kk] for kk in ("events", "threads", "loop_cpu_s", "event_cpu_s_sum")}
                               for k, v in tm.items()},
        },
        "overhead": {
            "stock_repeat_over_stock": ratio(tm, "fpstock", "fpstock_rep"),
            "geant4_frame_pointers_over_stock": ratio(tm, "fpstock", "g4fp"),
            "geant4_and_dd4hep_frame_pointers_over_stock": ratio(tm, "fpstock", "fullfp"),
            "stock_repeat_over_stock_counter_node": ratio(tm, "stock", "stock_rep"),
            "perf_call_graph_sampling_over_fp_build": ratio(tm, "fullfp", "fullfp_cg"),
            "step_context_actions_over_call_graph_run": ratio(tm, "fullfp_cg", "fullfp_cg_tag"),
            "perf_stat_over_stock": ratio(tm, "stock", "stat_core"),
            "perf_record_counters_over_stock": ratio(tm, "stock", "rec_miss"),
            "allocation_counter_over_stock": ratio(tm, "stock", "malloc"),
            "note": "ratios of event CPU time on the same 16 events with one thread, paired by event; the runs of "
                    "one role ran at the same time, one per CCX of one node (callgraph role: fpstock, g4fp, fullfp, "
                    "fullfp_cg, fullfp_cg_tag; counters role: stock, stat_*, rec_*, malloc)",
        },
        "call_tree": {
            "source": "fullfp_cg: perf record -e cycles:u --call-graph fp -F 1999, frame-pointer build, one thread",
            "samples_in_event_loop": main_ct["samples_in_event_loop"],
            "anchored_share": main_ct["anchored_share"],
            "min_share_kept": 2e-4,
            "tree": main_ct["tree"],
            "unanchored": main_ct["unanchored"],
            "functions_inclusive": main_ct["functions"][:150],
            "functions_exclusive": main_ct["functions_by_exclusive"][:100],
            "leaf_categories": main_ct["leaf_categories"],
        },
        "phases": phase_section(ct, ct_notag, ct_mt),
        "counters": counters_section(job),
        "scaling": {"ttbar": ttbar_scaling(a.baseline), "single_particle": single_particle(a.single_dir or job, a.baseline)},
        "memory": {"allocation": {}, "rss_growth": rss_growth(a.baseline)},
    }
    for n, key in (("malloc", "single_thread"), ("malloc_mt4", "four_threads")):
        al = maybe(os.path.join(job, n, "alloc.json"))
        if al:
            t["memory"]["allocation"][key] = al
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(t, f, indent=1)
    made = plots(t, a.img, None)
    print("wrote", a.out)
    for m in made:
        print("wrote", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
