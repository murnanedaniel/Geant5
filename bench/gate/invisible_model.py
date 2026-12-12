#!/usr/bin/env python3
"""A learned decision at birth on the records of --invisible-census-dump (docs/benchmarks/invisible_subtrees.md).

    invisible_model.py --train DIR [--test-other DIR] --out DIR [--reference 83.6] [--sample 0.002]

DIR holds tracks_<pid>_<thread>.bin of one pool. Events of --train are split by a hash of (process, event): half train, half test.
For a score s, a track is killed if s >= threshold, and it removes its subtree unless an ancestor is killed too. The removed time and
the lost deposits, deposit steps and truth tracks follow exactly from the subtree sums of the records, for every threshold at once.
Losses: per calorimeter, lost energy in the readout window over its total; deposit steps in the other sensitive volumes (tracker and
muon system) over their total; tracks that the truth record keeps or could keep over their total. Curves are read where the largest of
these six shares first passes 0.001%, 0.01% and 0.03%, and also where the largest calorimeter loss alone does.
"""
import argparse
import glob
import json
import os
import re
import time

import numpy as np

REC = np.dtype([("event", "<i4"), ("id", "<i4"), ("parent", "<i4"), ("part", "u1"), ("where", "u1"), ("flags", "u1"), ("tbin", "u1"),
                ("mat", "<u2"), ("pad", "<u2")] + [(n, "<f4") for n in ("e", "x", "y", "z", "dx", "dy", "dz", "t", "up", "down", "along",
                "safety", "depth", "ownNs", "subNs", "subTracks")] + [("subDep", "<f4", (12,)), ("subOther", "<f4"), ("subTruth", "<f4")])
assert REC.itemsize == 140
CALO = ["ECal barrel", "ECal endcap", "HCal barrel", "HCal endcap"]
LOSSES = [1e-5, 1e-4, 3e-4]
# Pre-filters: the model runs only on these tracks, and its cost is charged only for them. part: 0 e-, 1 e+, 2 gamma, 3 neutron.
PREFILTERS = {
    "all tracks": lambda r: np.ones(len(r), bool),
    "gamma, neutron > 1 MeV": lambda r: np.isin(r["part"], (2, 3)) & (r["e"] > 1),
    "gamma, neutron, e- > 1 MeV": lambda r: np.isin(r["part"], (0, 2, 3)) & (r["e"] > 1),
    "gamma, neutron > 3 MeV": lambda r: np.isin(r["part"], (2, 3)) & (r["e"] > 3),
    "any > 10 MeV": lambda r: r["e"] > 10,
}


def concentration(r, ev):
    """How the time of maximal invisible subtrees is spread over their roots."""
    inv = (r["flags"] & 4) == 0
    dense = np.unique(ev, return_inverse=True)[1].astype(np.int64)
    key = dense * 2**31 + r["id"].astype(np.int64)
    pkey = dense * 2**31 + r["parent"].astype(np.int64)
    pos = np.clip(np.searchsorted(key, pkey), 0, len(r) - 1)
    has = (r["parent"] > 0) & (key[pos] == pkey)
    parent_inv = has & inv[pos]
    roots = inv & ~parent_inv
    t = np.sort(r["subNs"][roots].astype(np.float64))[::-1]
    total = r["ownNs"].sum(dtype=np.float64)
    out = {"invisible_share": float(t.sum() / total), "roots_per_event": float(roots.sum() / len(np.unique(ev))),
           "tracks_per_event": float(len(r) / len(np.unique(ev)))}
    for q in (0.01, 0.05, 0.10):
        k = max(1, int(round(q * len(t))))
        out[f"top {q:.0%} of roots"] = float(t[:k].sum() / total)
    for name, f in PREFILTERS.items():
        m = f(r)
        out[f"prefilter {name}"] = {"tracks_share": float(m.mean()), "invisible_root_time_share": float(r["subNs"][roots & m].sum() / total)}
    return out


def load(d):
    parts = []
    for f in sorted(glob.glob(f"{d}/tracks_*.bin")):
        r = np.fromfile(f, dtype=REC)
        pid = int(re.search(r"tracks_(\d+)_", f).group(1))
        parts.append((r, np.full(len(r), pid, np.int64)))
    r = np.concatenate([p[0] for p in parts]); pid = np.concatenate([p[1] for p in parts])
    ev = pid * 1_000_000 + r["event"]
    order = np.lexsort((r["id"], ev))
    return r[order], ev[order]


def features(r):
    lg = lambda v: np.log10(np.clip(v, 1e-4, 1e9))
    rho = np.hypot(r["x"], r["y"])
    radial = np.where(rho > 0, (r["x"] * r["dx"] + r["y"] * r["dy"]) / np.maximum(rho, 1e-9), 0)
    near = np.where(r["up"] >= 0, np.minimum(r["up"], r["down"]), -1)
    cols = [r["part"], r["where"], r["mat"], lg(r["e"]), rho, np.abs(r["z"]), r["dz"], radial, r["t"],
            np.where(r["up"] >= 0, lg(r["up"] + 1e-3), -5), np.where(r["down"] >= 0, lg(r["down"] + 1e-3), -5),
            np.where(near >= 0, lg(near + 1e-3), -5), np.where(r["along"] >= 0, lg(r["along"] + 1e-3), -5),
            np.where(r["safety"] >= 0, lg(r["safety"] + 1e-3), -5), r["depth"], (r["flags"] & 8) > 0]
    return np.column_stack(cols).astype(np.float32)


NAMES = ["particle", "region", "material", "log10 E", "r", "|z|", "cos theta", "radial direction", "time", "up", "down", "nearest",
         "along direction", "safety", "depth", "in sensitive"]
CATEGORICAL = [0, 1, 2]


N_CELLS = 5 * 4 * 14 * 10
DIST_EDGES = np.array([0.5, 1, 2, 5, 10, 20, 50], np.float32)


def cell_key(rr):
    """The cell of the table: particle, region, energy bin (2 per decade from 10 keV) and distance bin to the nearest sensitive layer,
    as dbinOf of Geant5InvisibleCensus.cpp: 0 outside the staves, 1 in a sensitive slab, 2 to 9 by the edges in mm."""
    e = rr["e"].astype(np.float64)                     # the float of the record, in double as in C++
    eb = np.clip(np.floor((np.log10(np.maximum(e, 1e-9)) + 2) * 2), 0, 13).astype(np.int64)
    near = np.where(rr["up"] >= 0, np.minimum(rr["up"], rr["down"]), np.float32(-1))
    db = np.where(near < 0, 0, np.where(near == 0, 1, 2 + np.searchsorted(DIST_EDGES, near, side="right"))).astype(np.int64)
    return ((rr["part"].astype(np.int64) * 4 + rr["where"]) * 14 + eb) * 10 + db


def ancestors_max(score, ev, rid, parent):
    """Largest score among the ancestors of each track (-inf for a primary), by pointer jumping inside each event."""
    n = len(score)
    key = ev * 2**31 + rid
    pkey = ev * 2**31 + parent
    pos = np.searchsorted(key, pkey)
    ok = (parent > 0) & (pos < n)
    ok[ok] = key[pos[ok]] == pkey[ok]
    up = np.where(ok, pos, -1)
    best = np.where(ok, score[np.maximum(up, 0)], -np.inf)
    while (up >= 0).any():
        nxt = np.where(up >= 0, up[np.maximum(up, 0)], -1)
        cand = np.where(up >= 0, best[np.maximum(up, 0)], -np.inf)
        best = np.maximum(best, cand)
        up = nxt
    return best


def curve(score, r, ev):
    """Removed time and losses as functions of the threshold, at every distinct score."""
    dense = np.unique(ev, return_inverse=True)[1].astype(np.int64)        # sorted like ev, small enough for the key
    anc = ancestors_max(score, dense, r["id"].astype(np.int64), r["parent"].astype(np.int64))
    eff = score > anc                                  # killed alone for thresholds in (anc, score]
    roots = r["parent"] == 0
    tot = {"ns": r["ownNs"].sum(dtype=np.float64), "dep": r["subDep"][roots].reshape(-1, 4, 3).sum(axis=(0, 2), dtype=np.float64),
           "dep_third": r["subDep"][roots].sum(axis=0, dtype=np.float64), "other": r["subOther"][roots].sum(dtype=np.float64),
           "truth": r["subTruth"][roots].sum(dtype=np.float64), "tracks": float(len(r)), "events": float(len(np.unique(ev)))}
    w = {"ns": r["subNs"], "other": r["subOther"], "truth": r["subTruth"], "tracks": r["subTracks"]}
    dep4 = r["subDep"].reshape(-1, 4, 3).sum(axis=2)
    i = np.where(eff)[0]
    # +w at threshold = score (inclusive), -w at threshold = anc (exclusive): sort events by threshold, descending
    th = np.concatenate([score[i], anc[i]])
    sign = np.concatenate([np.ones(len(i)), -np.ones(len(i))])
    keep = np.isfinite(th)
    th, sign, idx = th[keep], sign[keep], np.concatenate([i, i])[keep]
    order = np.argsort(-th, kind="stable")
    th, sign, idx = th[order], sign[order], idx[order]
    out = {"threshold": th}
    for k, v in w.items():
        out[k] = np.cumsum(sign * v[idx], dtype=np.float64)
    out["dep"] = np.cumsum(sign[:, None] * dep4[idx], axis=0, dtype=np.float64)
    out["dep_third"] = np.cumsum(sign[:, None] * r["subDep"][idx], axis=0, dtype=np.float64)
    # tracks: count of killed outermost tracks
    out["killed"] = np.cumsum(sign, dtype=np.float64)
    loss = out["dep"] / np.maximum(tot["dep"], 1e-30)
    out["calo_loss"] = loss.max(axis=1)
    out["max_loss"] = np.maximum(out["calo_loss"], np.maximum(out["other"] / max(tot["other"], 1), out["truth"] / max(tot["truth"], 1)))
    last = np.r_[th[1:] != th[:-1], True]               # the state after all changes at one threshold
    out = {k: v[last] for k, v in out.items()}
    return out, tot


def read(c, tot, limit, ns_per_track_model, reference, loop_share, on="max_loss", decided=None):
    ok = np.where(np.maximum.accumulate(c[on]) <= limit)[0]
    if len(ok) == 0:
        return {"loss_limit": limit, "on": on, "removed_share": 0.0}
    j = ok[-1]
    removed = c["ns"][j] / tot["ns"]
    decided = tot["tracks"] if decided is None else decided
    cost = ns_per_track_model * decided / tot["ns"]
    return {"loss_limit": limit, "on": on, "threshold": float(c["threshold"][j]), "tracks_per_event_decided": decided / tot["events"], "removed_share": float(removed),
            "removed_node_ms": float(removed * loop_share * reference), "decision_cost_share": float(cost),
            "net_node_ms": float((removed - cost) * loop_share * reference),
            "loss_by_calorimeter": dict(zip(CALO, (c["dep"][j] / tot["dep"]).tolist())),
            "loss_by_third": (c["dep_third"][j] / np.maximum(tot["dep_third"], 1e-30)).tolist(),
            "other_hit_steps_lost_share": float(c["other"][j] / max(tot["other"], 1)), "truth_tracks_lost": float(c["truth"][j]),
            "truth_tracks_total": tot["truth"], "killed_tracks": float(c["killed"][j]), "removed_tracks": float(c["tracks"][j])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--train", required=True)
    ap.add_argument("--test-other")
    ap.add_argument("--out", required=True)
    ap.add_argument("--reference", type=float, default=83.6)
    ap.add_argument("--loop-share", type=float, default=0.95, help="share of the reference in the time of tracks")
    ap.add_argument("--train-rows", type=int, default=4_000_000)
    ap.add_argument("--sample", type=float, default=0.002, help="share of records kept in the output")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(1)
    r, ev = load(a.train)
    h = (ev * 2654435761) % 1000
    is_train = h % 2 == 0
    sets = {"test_1187": (r[~is_train], ev[~is_train])}
    if a.test_other:
        r2, ev2 = load(a.test_other)
        sets["other_run"] = (r2, ev2)
    tr = r[is_train]
    X = features(tr)
    y = (tr["flags"] & 4) == 0
    print(f"records: train {len(tr)} in {len(np.unique(ev[is_train]))} events; " + ", ".join(f"{k} {len(v[0])} in {len(np.unique(v[1]))} events" for k, v in sets.items()))
    print(f"invisible tracks in train: {y.mean():.3f}")
    pick = rng.choice(len(tr), size=min(a.train_rows, len(tr)), replace=False)
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    models = {}
    t0 = time.time()
    # Weight each track by the time of its subtree: what matters is the time removed.
    wgt = np.maximum(tr["subNs"][pick], 1.0)
    gbt = HistGradientBoostingClassifier(max_iter=200, max_depth=8, learning_rate=0.1, categorical_features=CATEGORICAL, random_state=1)
    gbt.fit(X[pick], y[pick], sample_weight=wgt / wgt.mean())
    models["tree"] = lambda Z: gbt.predict_proba(Z)[:, 1]
    print(f"tree trained in {time.time() - t0:.0f} s")
    small_gbt = HistGradientBoostingClassifier(max_iter=20, max_depth=6, learning_rate=0.3, categorical_features=CATEGORICAL, random_state=1)
    small_gbt.fit(X[pick], y[pick], sample_weight=wgt / wgt.mean())
    models["small tree"] = lambda Z: small_gbt.predict_proba(Z)[:, 1]
    t0 = time.time()
    small = pick[: min(1_000_000, len(pick))]
    sc = StandardScaler().fit(X[small])
    mlp = MLPClassifier(hidden_layer_sizes=(32, 32), max_iter=30, random_state=1, early_stopping=True)
    mlp.fit(sc.transform(X[small]), y[small])
    models["mlp"] = lambda Z: mlp.predict_proba(sc.transform(Z))[:, 1]
    print(f"mlp trained in {time.time() - t0:.0f} s")
    # Table: share of invisible time per cell of particle, region, energy bin and nearest-distance bin, from the train half.
    cells = cell_key
    ct = cells(tr)
    inv_ns = np.bincount(ct, tr["subNs"] * y, N_CELLS)
    all_ns = np.bincount(ct, tr["subNs"], N_CELLS)
    table = np.where(all_ns > 0, inv_ns / np.maximum(all_ns, 1e-30), 0)
    # Inference cost per track, one thread, batches of 1,000 rows.
    from threadpoolctl import threadpool_limits
    cost = {}
    Z = features(sets["test_1187"][0][:100_000])
    with threadpool_limits(1):
        for name in ("tree", "small tree", "mlp"):
            f = models[name]
            t0 = time.perf_counter()
            for k in range(0, len(Z), 1000):
                f(Z[k:k + 1000])
            cost[name] = (time.perf_counter() - t0) / len(Z) * 1e9
    # A C++ evaluation of the tree: one comparison per level per tree, about 1 ns each. A table lookup: about 5 ns.
    cxx = {"tree": gbt.n_iter_ * 8 * 1.0, "small tree": small_gbt.n_iter_ * 6 * 1.0, "mlp": (16 * 32 + 32 * 32 + 32) * 0.5, "table": 5.0}
    result = {"python_ns_per_track": cost, "cxx_ns_per_track_estimate": cxx, "tree_iterations": int(gbt.n_iter_), "sets": {}}
    print("inference per track, python one thread: " + ", ".join(f"{k} {v:.0f} ns" for k, v in cost.items())
          + "; C++ estimate: " + ", ".join(f"{k} {v:.0f} ns" for k, v in cxx.items()))
    for sname, (rs, es) in sets.items():
        Xs = features(rs)
        res = {"records": int(len(rs)), "events": int(len(np.unique(es)))}
        res["concentration"] = concentration(rs, es)
        print(f"{sname}: " + ", ".join(f"{k} {v:.2%}" if isinstance(v, float) and v < 1 else f"{k} {v}" for k, v in res["concentration"].items()))
        masks = {name: f(rs) for name, f in PREFILTERS.items()}
        for mname in ("table", "small tree", "tree", "mlp"):
            s0 = table[cells(rs)] if mname == "table" else models[mname](Xs)
            s0 = s0.astype(np.float64) + 1e-12 * rng.random(len(s0))          # break ties
            for fname, mask in masks.items():
                if mname == "table" and fname != "all tracks":
                    continue
                s = np.where(mask, s0, -np.inf)
                c, tot = curve(s, rs, es)
                key = f"{mname} | {fname}"
                res[key] = [read(c, tot, L, cxx[mname], a.reference, a.loop_share, decided=float(mask.sum())) for L in LOSSES]
                res[key + " | calorimeters only"] = [read(c, tot, L, cxx[mname], a.reference, a.loop_share, "calo_loss", float(mask.sum())) for L in LOSSES]
                k = np.unique(np.linspace(0, len(c["ns"]) - 1, 400).astype(int))
                res[key + " | curve"] = {"removed_share": (c["ns"][k] / tot["ns"]).tolist(), "max_loss": c["max_loss"][k].tolist(),
                                         "calo_loss": c["calo_loss"][k].tolist(), "truth_lost": c["truth"][k].tolist(),
                                         "other_lost_share": (c["other"][k] / max(tot["other"], 1)).tolist()}
                for x in res[key]:
                    print(f"{sname:10} {key:38} loss<={x['loss_limit']:.3%}: removed {x['removed_share']:.2%} of track time"
                          + (f", {x['removed_node_ms']:.2f} node-ms, decision {x['decision_cost_share']:.2%} on {x['tracks_per_event_decided']:.0f} tracks/event, "
                             f"net {x['net_node_ms']:.2f}; truth lost {x['truth_tracks_lost']:.0f} of {x['truth_tracks_total']:.0f}, "
                             f"other hit steps {x['other_hit_steps_lost_share']:.1e}; calo " + ", ".join(f"{v:.1e}" for v in x["loss_by_calorimeter"].values())
                             if "threshold" in x else ""))
        res["totals"] = {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in tot.items()}
        result["sets"][sname] = res
    json.dump(result, open(f"{a.out}/model.json", "w"), indent=1)
    # a small sample of the records, for later checks
    keep = rng.random(len(r)) < a.sample
    r[keep].tofile(f"{a.out}/sample_records.bin")
    print(f"kept {keep.sum()} records in sample_records.bin")


if __name__ == "__main__":
    main()
