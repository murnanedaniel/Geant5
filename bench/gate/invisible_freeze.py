#!/usr/bin/env python3
"""Freeze a table for the decision at birth on training events only (docs/benchmarks/invisible_subtrees.md, shadow run).

    invisible_freeze.py --records DIR --out DIR [--limits 1e-4,3e-4] [--min-tracks 1000]

The events of DIR are split by event number: even events fit the table, odd events calibrate it. Two scores per cell of the table
(particle, region, energy bin, distance bin; cell_key of invisible_model.py), both from the even events:
  share  the invisible share of the subtree time of the tracks born in the cell
  ratio  the subtree time over the weighted loss, sum over the six losses of the lost amount over its total (Astra 6.3)
Cells with fewer than --min-tracks tracks are never selected. A cell is selected whole: no random split of ties. For every limit the
score and threshold that remove the most time on the odd events while all six losses stay at or under the limit are frozen.
Output: kill_table.txt (read by Geant5KillShadow.cpp) and freeze.json with the calibration readings.
"""
import argparse
import json
import os

import numpy as np

import invisible_model as m


def scores(tr, min_tracks):
    ct = m.cell_key(tr)
    inv = (tr["flags"] & 4) == 0
    n = np.bincount(ct, minlength=m.N_CELLS)
    t_all = np.bincount(ct, tr["subNs"], m.N_CELLS)
    t_inv = np.bincount(ct, tr["subNs"] * inv, m.N_CELLS)
    roots = tr["parent"] == 0
    dep_tot = tr["subDep"][roots].reshape(-1, 4, 3).sum(axis=(0, 2), dtype=np.float64)
    other_tot = tr["subOther"][roots].sum(dtype=np.float64)
    truth_tot = tr["subTruth"][roots].sum(dtype=np.float64)
    dep4 = tr["subDep"].reshape(-1, 4, 3).sum(axis=2).astype(np.float64)
    loss = (dep4 / np.maximum(dep_tot, 1e-30)).sum(axis=1) + tr["subOther"] / max(other_tot, 1) + tr["subTruth"] / max(truth_tot, 1)
    l_all = np.bincount(ct, loss, m.N_CELLS)
    ok = n >= min_tracks
    share = np.where(ok & (t_all > 0), t_inv / np.maximum(t_all, 1e-30), -np.inf)
    ratio = np.where(ok, np.log10(np.maximum(t_all, 1e-30) / (l_all + 1e-12 * np.maximum(t_all, 1e-30) + 1e-30)), -np.inf)
    return {"share": share, "ratio": ratio}, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limits", default="1e-4,3e-4")
    ap.add_argument("--min-tracks", type=int, default=1000)
    ap.add_argument("--reference", type=float, default=83.6)
    ap.add_argument("--loop-share", type=float, default=0.95)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    r, ev = m.load(a.records)
    local = ev % 1_000_000
    fit, cal = local % 2 == 0, local % 2 == 1
    tr, rc, ec = r[fit], r[cal], ev[cal]
    print(f"records: fit {fit.sum()} in {len(np.unique(ev[fit]))} events, calibrate {cal.sum()} in {len(np.unique(ec))} events")
    sc, n = scores(tr, a.min_tracks)
    keys = m.cell_key(rc)
    frozen, readings = {}, {}
    for name, table in sc.items():
        c, tot = m.curve(table[keys].astype(np.float64), rc, ec)
        readings[name] = (c, tot)
    out = {"min_tracks": a.min_tracks, "cells_with_support": int((n >= a.min_tracks).sum()), "policies": []}
    for lim in [float(x) for x in a.limits.split(",")]:
        best = None
        for name, (c, tot) in readings.items():
            x = m.read(c, tot, lim, 0.0, a.reference, a.loop_share)
            print(f"limit {lim:.3%} score {name}: removed {x['removed_share']:.2%} of track time" + (f", threshold {x['threshold']:.6g}, "
                  f"killed {x['killed_tracks'] / tot['events']:.0f} tracks per event, truth lost {x['truth_tracks_lost']:.0f} of {x['truth_tracks_total']:.0f}, "
                  "calo " + ", ".join(f"{v:.1e}" for v in x["loss_by_calorimeter"].values()) if "threshold" in x else ""))
            if "threshold" in x and (best is None or x["removed_share"] > best[1]["removed_share"]):
                best = (name, x)
        if best is None:
            raise SystemExit(f"no point under {lim}")
        name, x = best
        cells = int((sc[name] >= x["threshold"]).sum())
        out["policies"].append({"limit": lim, "score": name, "threshold": x["threshold"], "cells_selected": cells, "calibration": x})
        frozen[lim] = (name, x["threshold"])
        print(f"frozen for {lim:.3%}: score {name}, threshold {x['threshold']:.6g}, {cells} cells")
    lims = sorted(frozen)
    with open(f"{a.out}/kill_table.txt", "w") as f:
        f.write("# Geant5 decision at birth, frozen on training events (bench/gate/invisible_freeze.py)\n")
        f.write("# cell = ((particle * 4 + region) * 14 + energy bin) * 10 + distance bin; a track is selected by policy k if score_k >= threshold_k\n")
        f.write("policies " + " ".join(f"{lim:g}" for lim in lims) + "\n")
        f.write("thresholds " + " ".join(f"{frozen[lim][1]!r}" for lim in lims) + "\n")
        # For a diagnostic only: every cell with support, ranked by the score of the last policy (0 = first to be selected).
        diag = sc[frozen[lims[-1]][0]]
        order = [k for k in np.argsort(-diag, kind="stable") if np.isfinite(diag[k])]
        rank = {k: i for i, k in enumerate(order)}
        f.write(f"# diagnostic ranks by score {frozen[lims[-1]][0]}: {len(order)} cells\n")
        for k in range(m.N_CELLS):
            vals = [sc[frozen[lim][0]][k] for lim in lims]
            sel = [v >= frozen[lim][1] for v, lim in zip(vals, lims)]
            if any(sel) or k in rank:
                f.write(f"{k} " + " ".join("1" if s_ else "0" for s_ in sel) + f" {rank.get(k, -1)}\n")
    out["diagnostic_ranks"] = {"score": frozen[lims[-1]][0], "cells": len(order), "scores": [float(diag[k]) for k in order]}
    json.dump(out, open(f"{a.out}/freeze.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
