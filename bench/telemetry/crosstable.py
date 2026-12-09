#!/usr/bin/env python3
"""Subdetector x particle x process table of stepping time and steps, from the plugin files of a
cost map run (bench.py costmap; one file per profiled worker).

  python3 bench/telemetry/crosstable.py plugin_costmap/prof*.json --csv crosstable.csv \
      --json crosstable.json --img docs/benchmarks/img/telemetry_crosstable.png

Shares are of the time seen by the stepping action, summed over the workers. The time of a step is
charged to the process that limited it. The standard error of a share is a delete-one jackknife
over the workers, which hold disjoint events. Needs numpy and matplotlib for --img.
"""
import argparse
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import costmap as cm  # noqa: E402

PANELS = [("ECal barrel", ("ECalBarrel",)), ("ECal endcap", ("ECalEndcap",)),
          ("HCal endcap", ("HCalEndcap",)), ("HCal barrel", ("HCalBarrel",)),
          ("Trackers", ("Pixels", "ShortStrips", "LongStrips")), ("Everything else", None)]
ROWS = ["e-", "e+", "gamma", "neutron", "other hadrons and ions", "other"]
COLS = ["Transportation", "msc", "eIoni", "eBrem", "phot", "compt", "hIoni/ionIoni/muIoni", "hadElastic", "hadInelastic",
        "other"]
HADRONS = ("pi+-", "proton", "kaon", "ion", "light ion")
# One sequential hue, light to dark (steps 100 to 700).
RAMP = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
TEXT = "#1f1f1f"
TEXT2 = "#5f5f5f"


def read(paths):
    """Per worker: {(subdetector, particle group, process group): [steps, seconds]}, events."""
    workers = []
    for p in paths:
        with open(p) as f:
            d = json.load(f)
        tps = d["ticks_per_second"] or 1.0
        regions, particles, processes = d["regions"], d["particles"], d["processes"]
        cells = collections.defaultdict(lambda: [0, 0.0])
        for r, pa, pr, _eb, steps, ticks, _length, _edep in d["step_cells"]:
            key = (cm.subdetector(regions[r]), cm.particle_group(particles[pa]), cm.process_group(processes[pr]))
            c = cells[key]
            c[0] += steps
            c[1] += ticks / tps
        workers.append({"path": p, "events": d["n_events"], "cells": cells,
                        "cpu_s": sum(e["cpu_s"] for e in d["events"])})
    return workers


def table(workers):
    tot_steps = sum(c[0] for w in workers for c in w["cells"].values())
    tot_s = sum(c[1] for w in workers for c in w["cells"].values())
    events = sum(w["events"] for w in workers)
    w_tot = [sum(c[1] for c in w["cells"].values()) for w in workers]
    keys = set(k for w in workers for k in w["cells"])
    n = len(workers)
    rows = []
    for k in keys:
        steps = sum(w["cells"][k][0] for w in workers if k in w["cells"])
        sec = sum(w["cells"][k][1] for w in workers if k in w["cells"])
        share = sec / tot_s
        se = 0.0
        if n > 1:
            loo = [(sec - (w["cells"][k][1] if k in w["cells"] else 0.0)) / (tot_s - t) for w, t in zip(workers, w_tot)]
            m = sum(loo) / n
            se = ((n - 1) / n * sum((x - m) ** 2 for x in loo)) ** 0.5
        rows.append({"subdetector": k[0], "particle": k[1], "process": k[2], "steps": steps, "seconds": sec,
                     "time_share": share, "time_share_se": se, "step_share": steps / tot_steps,
                     "ns_per_step": 1e9 * sec / steps if steps else 0.0, "steps_per_event": steps / events})
    rows.sort(key=lambda r: -r["seconds"])
    totals = {"events": events, "workers": n, "steps": tot_steps, "stepping_seconds": tot_s,
              "event_cpu_seconds": sum(w["cpu_s"] for w in workers), "cells": len(rows)}
    return rows, totals


def panel_of(sub):
    for i, (_name, members) in enumerate(PANELS):
        if members is None or sub in members:
            return i


def row_of(part):
    if part in ROWS:
        return ROWS.index(part)
    return ROWS.index("other hadrons and ions") if part in HADRONS else ROWS.index("other")


def col_of(proc):
    return COLS.index(proc) if proc in COLS else COLS.index("other")


def grid(rows):
    g = [[[0.0] * len(COLS) for _ in ROWS] for _ in PANELS]
    for r in rows:
        g[panel_of(r["subdetector"])][row_of(r["particle"])][col_of(r["process"])] += 100 * r["time_share"]
    return g


def figure(rows, totals, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, PowerNorm
    g = grid(rows)
    vmax = max(v for p in g for r in p for v in r)
    cmap = LinearSegmentedColormap.from_list("seq", RAMP)
    norm = PowerNorm(0.5, vmin=0, vmax=vmax)
    plt.rcParams.update({"font.size": 9})
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 6.6), sharex=True, sharey=True)
    for i, ax in enumerate(axes.flat):
        im = ax.imshow(g[i], cmap=cmap, norm=norm, aspect="auto")
        for y in range(len(ROWS)):
            for x in range(len(COLS)):
                v = g[i][y][x]
                if v >= 0.05:
                    ax.text(x, y, "%.1f" % v, ha="center", va="center", fontsize=8,
                            color="white" if norm(v) > 0.55 else TEXT)
        ax.set_title("%s: %.1f%%" % (PANELS[i][0], sum(map(sum, g[i]))), loc="left", color=TEXT, fontsize=10)
        ax.set_xticks(range(len(COLS)))
        ax.set_xticklabels(COLS, rotation=40, ha="right", color=TEXT2)
        ax.set_yticks(range(len(ROWS)))
        ax.set_yticklabels(ROWS, color=TEXT2)
        ax.set_xticks([x - 0.5 for x in range(1, len(COLS))], minor=True)
        ax.set_yticks([y - 0.5 for y in range(1, len(ROWS))], minor=True)
        ax.grid(which="minor", color="white", linewidth=2)
        ax.tick_params(which="both", length=0)
        for s in ax.spines.values():
            s.set_visible(False)
    fig.suptitle("Stepping time of the golden unit by subdetector, particle and the process that limited the step "
                 "(%% of stepping time, %d events)" % totals["events"], x=0.01, ha="left", color=TEXT, fontsize=11)
    fig.tight_layout(rect=(0, 0, 0.93, 0.96))
    cax = fig.add_axes([0.945, 0.2, 0.012, 0.6])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("% of stepping time", color=TEXT2)
    cb.outline.set_visible(False)
    cb.ax.tick_params(colors=TEXT2, length=0)
    fig.savefig(path, dpi=130, facecolor="white")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plugin_json", nargs="+")
    ap.add_argument("--csv")
    ap.add_argument("--json")
    ap.add_argument("--img")
    ap.add_argument("--top", type=int, default=25)
    a = ap.parse_args(argv)
    rows, totals = table(read(a.plugin_json))
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["subdetector", "particle", "process", "time_share", "time_share_se", "step_share",
                        "ns_per_step", "steps_per_event", "steps", "seconds"])
            for r in rows:
                w.writerow([r["subdetector"], r["particle"], r["process"], "%.6f" % r["time_share"],
                            "%.6f" % r["time_share_se"], "%.6f" % r["step_share"], "%.1f" % r["ns_per_step"],
                            "%.1f" % r["steps_per_event"], r["steps"], "%.4f" % r["seconds"]])
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"schema": "geant5.crosstable.v1", "totals": totals, "panels": [p[0] for p in PANELS],
                       "rows": ROWS, "columns": COLS, "grid_percent": [[[round(v, 3) for v in r] for r in p]
                                                                       for p in grid(rows)],
                       "cells": [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()}
                                 for r in rows]}, f, indent=1)
    if a.img:
        figure(rows, totals, a.img)
    print("%d events, %d workers, %d cells, %.0f steps per event, stepping %.1f s, event CPU %.1f s" % (
        totals["events"], totals["workers"], totals["cells"], totals["steps"] / totals["events"],
        totals["stepping_seconds"], totals["event_cpu_seconds"]))
    print("| Subdetector | Particle | Process | Time | +- | Steps | ns per step | Steps per event |")
    print("|---|---|---|---|---|---|---|---|")
    cum = 0.0
    for r in rows[:a.top]:
        cum += r["time_share"]
        print("| %s | %s | %s | %.1f%% | %.2f | %.1f%% | %s | %s |" % (
            r["subdetector"], r["particle"], r["process"], 100 * r["time_share"], 100 * r["time_share_se"],
            100 * r["step_share"], format(round(r["ns_per_step"]), ","), format(round(r["steps_per_event"]), ",")))
    print("top %d cells: %.1f%% of stepping time" % (a.top, 100 * cum))
    return 0


if __name__ == "__main__":
    sys.exit(main())
