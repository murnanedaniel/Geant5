#!/usr/bin/env python3
"""Bound on a layered-slab navigator for the ECal, from the shadow trace of G5SlabTraceAction.

    slab_bound.py <trace dir> [<trace dir> ...] [--json out.json]

The trace (bench/plugin/src/Geant5SlabTrace.cpp) holds, for a sample of tracks, every step that
starts in an ECal region, with its start point and direction in the frame of its container
(the volume below the ECal envelope, a stave). This script asks, per container:

1. Is it a lateral stack of uniform layers? The boundary points of steps that stay in the
   container lie on planes perpendicular to one local axis if it is. The stacking axis is the
   axis along which those points take the fewest distinct values; the share of boundary points
   on the plane set measures how uniform the stack is.
2. What would a slab navigator predict? From the start point and direction it computes the
   distance to the next plane along the direction of flight. A step is predicted exactly if
     - it ends on a boundary inside the container and the predicted plane is the plane it
       ends on (same distance within --tol), or
     - it ends by physics or a step limit and the next plane is farther than the step.
   Steps that leave the container (lateral faces, the envelope) are counted apart: a slab
   navigator needs the distance to the container's own faces for them.
   This compares step lengths. It does not check the slice or material the step ends in.
3. How many boundaries does a neutral flight cross? A flight is the stretch of a gamma or
   neutron track between two physics steps (or the start or end of the track) inside the ECal;
   the count is its number of boundary-limited steps.

The per-particle counters of all steps (not sampled), from slab_names_<pid>.txt, give the share
of all ECal steps that end on a boundary and that change container.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

REC = np.dtype([
    ("event", "<i4"), ("track", "<i4"), ("parent", "<i4"), ("particle", "<i2"), ("status", "i1"), ("process", "i1"),
    ("pre_c", "<i4"), ("post_c", "<i4"), ("pre3", "<i2"), ("pre4", "<i2"), ("post3", "<i2"), ("post4", "<i2"),
    ("pos", "<f4", 3), ("dir", "<f4", 3), ("length", "<f4"), ("ekin", "<f4"), ("post", "<f8", 3)])
assert REC.itemsize == 88
PARTICLES = ["gamma", "neutron", "e-", "e+", "other"]
GEOM_BOUNDARY = 1  # G4StepStatus fGeomBoundary


def load(dirs):
    recs, names, counts, procs = [], {}, {p: np.zeros(3, dtype=np.int64) for p in PARTICLES}, {}
    for k, d in enumerate(dirs):
        for f in sorted(glob.glob(os.path.join(d, "slab_*_*.bin"))):
            r = np.fromfile(f, dtype=REC)
            # container ids are per process: make them unique over files of different processes
            pid = os.path.basename(f).split("_")[1]
            tag = (k, pid)
            recs.append((tag, r))
        for f in glob.glob(os.path.join(d, "slab_names_*.txt")):
            pid = os.path.basename(f)[len("slab_names_"):-4]
            for line in open(f):
                w = line.split()
                if w[0] == "C":
                    names[((k, pid), int(w[1]))] = " ".join(w[2:])
                elif w[0] == "P":
                    procs[((k, pid), int(w[1]))] = w[2]
                elif w[0] == "N":
                    counts[w[1]] += np.array([int(x) for x in w[2:5]])
    return recs, names, counts, procs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--tol", type=float, default=2e-3, help="mm; distance tolerance (start points are float32)")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    recs, names, counts, procs = load(a.dirs)
    if not recs:
        sys.exit("no trace files")
    out = {"dirs": a.dirs, "all_steps": {p: dict(zip(["steps", "boundary", "change_container"], map(int, c)))
                                         for p, c in counts.items()}}

    # A container is (process, container id): ids are shared by the threads of one process. Names
    # are not unique (the barrel and both endcaps have staves of the same name and copy number).
    rows = []
    for tag, r in recs:
        if len(r) == 0:
            continue
        nc = int(max(r["pre_c"].max(), 0)) + 2
        lut = np.array([names.get((tag, i), "?") for i in range(nc - 1)] + ["?"], dtype=object)
        pre_name = np.array(["%s:%s:%d" % (tag[0], tag[1], c) for c in range(nc - 1)] + ["?"], dtype=object)[
            np.where(r["pre_c"] >= 0, r["pre_c"], nc - 1)]
        plut = np.array([procs.get((tag, i), "?") for i in range(128)], dtype=object)
        proc_name = plut[r["process"].astype(np.int64) % 128]
        rows.append((tag, r, pre_name, proc_name))
    r = np.concatenate([x[1] for x in rows])
    pre_name = np.concatenate([x[2] for x in rows])
    proc_name = np.concatenate([x[3] for x in rows])
    file_idx = np.concatenate([np.full(len(x[1]), i) for i, x in enumerate(rows)])
    boundary = r["status"] == GEOM_BOUNDARY
    same = r["pre_c"] == r["post_c"]
    # post container id is per process too; "same" compares ids of one process, which is valid.

    # 1. stacking axis and plane set per container name
    # The planes come from the events with an even number only (learn); the prediction is scored on the
    # events with an odd number, whose boundary points did not go into the planes.
    learn = r["event"] % 2 == 0
    cont = {}
    for name in np.unique(pre_name):
        m = (pre_name == name) & boundary & same & learn
        if m.sum() < 20:
            continue
        q = r["post"][m]
        uniq = [len(np.unique(np.round(q[:, i], 3))) for i in range(3)]
        ax = int(np.argmin(uniq))
        vals, cnt = np.unique(np.round(q[:, ax], 3), return_counts=True)
        # planes: values carrying at least 1e-4 of the points of this container (drops stray values)
        planes = np.sort(vals[cnt >= max(2, 1e-4 * m.sum())])
        on = np.isin(np.round(q[:, ax], 3), planes).mean()
        cont[name] = {"axis": ax, "planes": planes, "distinct_per_axis": uniq, "on_planes": float(on),
                      "boundary_steps": int(m.sum())}
    out["containers"] = {k: {"name": names.get(((int(k.split(":")[0]), k.split(":")[1]), int(k.split(":")[2])), "?"), "axis": v["axis"], "n_planes": int(len(v["planes"])), "distinct_per_axis": v["distinct_per_axis"],
                             "share_on_planes": round(v["on_planes"], 6), "boundary_steps": v["boundary_steps"],
                             "plane_span_mm": [float(v["planes"][0]), float(v["planes"][-1])] if len(v["planes"]) else None}
                         for k, v in sorted(cont.items())}

    # 2. slab prediction per step
    n = len(r)
    pred = np.full(n, np.inf)
    hit_plane = np.full(n, np.nan)
    for name, v in cont.items():
        m = np.where(pre_name == name)[0]
        ax, planes = v["axis"], v["planes"]
        x = r["pos"][m, ax].astype(np.float64)
        u = r["dir"][m, ax].astype(np.float64)
        # next plane in the direction of flight, beyond the start point by more than tol
        up = np.searchsorted(planes, x + a.tol, side="left")
        dn = np.searchsorted(planes, x - a.tol, side="right") - 1
        nxt = np.where(u > 0, np.where(up < len(planes), planes[np.minimum(up, len(planes) - 1)], np.nan),
                       np.where(dn >= 0, planes[np.maximum(dn, 0)], np.nan))
        with np.errstate(divide="ignore", invalid="ignore"):
            d = (nxt - x) / u
        d[~np.isfinite(d) | (d < 0)] = np.inf
        pred[m] = d
        hit_plane[m] = nxt
    length = r["length"].astype(np.float64)
    known = np.isin(pre_name, list(cont)) & ~learn
    out["scored_steps"] = int(known.sum())
    out["odd_event_steps_in_containers_without_planes"] = int((~learn & ~np.isin(pre_name, list(cont))).sum())
    out["physics_steps_with_no_plane_ahead"] = int((known & ~boundary & ~np.isfinite(pred)).sum())
    inner_b = boundary & same & known
    exact_b = inner_b & (np.abs(pred - length) <= a.tol + 1e-6 * length)
    phys = ~boundary & known
    exact_p = phys & (pred >= length - a.tol)
    edge = boundary & ~same
    res = {}
    for pi, p in enumerate(PARTICLES):
        mp = r["particle"] == pi
        tot = int((mp & known).sum())
        if tot == 0:
            continue
        res[p] = {
            "sampled_steps": tot,
            "boundary_inside_container": int((mp & inner_b).sum()),
            "boundary_predicted_exactly": int((mp & exact_b).sum()),
            "physics_steps": int((mp & phys).sum()),
            "physics_predicted_exactly": int((mp & exact_p).sum()),
            "steps_leaving_container": int((mp & edge & known).sum()),
            "share_predicted_exactly": round(float(((mp & exact_b) | (mp & exact_p)).sum()) / tot, 6),
            "share_leaving_container": round(float((mp & edge & known).sum()) / tot, 6),
        }
    out["prediction"] = res

    # where the misses are: boundary steps inside a container not predicted
    miss = inner_b & ~exact_b
    out["boundary_misses_by_particle"] = {p: int((miss & (r["particle"] == i)).sum()) for i, p in enumerate(PARTICLES)}
    if miss.any():
        dd = (pred - length)[miss]
        out["boundary_miss_pred_minus_actual_mm_quantiles"] = {q: float(np.quantile(dd[np.isfinite(dd)], q)) for q in (0.01, 0.1, 0.5, 0.9, 0.99)} if np.isfinite(dd).any() else None
        out["boundary_misses_with_no_plane_ahead"] = int((~np.isfinite(pred[miss])).sum())

    # 3. boundaries per neutral flight. Steps of one track are in order within a file.
    flights = {}
    for pi in (0, 1):
        m = np.where(r["particle"] == pi)[0]
        key = file_idx[m].astype(np.int64) * (1 << 40) + r["event"][m].astype(np.int64) * (1 << 24) + r["track"][m]
        b = boundary[m]
        # a flight ends at a physics step or at a change of track; leaving the ECal also ends it
        new_track = np.r_[True, key[1:] != key[:-1]]
        left = b & (r["post_c"][m] == -1)
        end = ~b | left | np.r_[new_track[1:], True]
        fid = np.cumsum(np.r_[True, end[:-1]]) - 1
        nb = np.bincount(fid, weights=b.astype(float))
        flights[PARTICLES[pi]] = {"flights": int(len(nb)), "median_boundaries": float(np.median(nb)),
                                  "mean_boundaries": float(nb.mean()),
                                  "quantiles": {q: float(np.quantile(nb, q)) for q in (0.1, 0.25, 0.75, 0.9, 0.99)},
                                  "share_flights_with_no_boundary": float((nb == 0).mean()),
                                  "flights_that_leave_the_ecal": int(left.sum())}
    out["flights"] = flights

    # processes that end the physics steps of neutrals
    out["physics_step_processes"] = {}
    for pi in (0, 1):
        m = (r["particle"] == pi) & ~boundary
        u, c = np.unique(proc_name[m], return_counts=True)
        out["physics_step_processes"][PARTICLES[pi]] = {str(k): int(v) for k, v in sorted(zip(u, c), key=lambda t: -t[1])}

    print(json.dumps(out, indent=1, default=float))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1, default=float)


if __name__ == "__main__":
    main()
