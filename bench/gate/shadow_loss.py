#!/usr/bin/env python3
"""Losses of a frozen decision at birth, from the shadow run (G5KillShadowEventAction, docs/benchmarks/invisible_subtrees.md).

    shadow_loss.py <dir with shadow_*.jsonl>[,<more>] [--json out.json]

For every policy: the lost share of calorimeter energy, cells and cells above threshold, per calorimeter and per layer group of
bench/em_layers.py, the lost share of tracker hits per collection and of truth particles, each with the event-to-event scatter.
A share is r = sum of losses / sum of totals over events; its standard error is sd(L_e - r D_e) / (mean D sqrt N) (ratio estimator).
"""
import argparse
import glob
import json

import numpy as np

CALO = ["ECal barrel", "ECal endcap", "HCal barrel", "HCal endcap"]
GROUPS = [("layer 1", 1, 1), ("layers 2-5", 2, 5), ("layers 6-10", 6, 10), ("layers 11-20", 11, 20), ("layers 21-", 21, 63)]
LAYERS = 64


def ratio(lost, total):
    lost, total = np.asarray(lost, float), np.asarray(total, float)
    n = len(total)
    if total.sum() <= 0:
        return {"share": 0.0, "se": 0.0, "lost": float(lost.sum()), "total": 0.0}
    r = lost.sum() / total.sum()
    se = float(np.std(lost - r * total, ddof=1) / (total.mean() * np.sqrt(n))) if n > 1 else float("nan")
    return {"share": float(r), "se": se, "lost": float(lost.sum()), "total": float(total.sum())}


def load(dirs):
    rows = []
    for d in dirs:
        for f in sorted(glob.glob(f"{d}/shadow_*.jsonl")):
            rows += [json.loads(line) for line in open(f)]
    return rows


def summary(rows):
    n = len(rows)
    P = len(rows[0]["selected"])
    E = np.array([r["energy"] for r in rows]).reshape(n, 4, LAYERS, 1 + P)
    C = np.array([r["cells"] for r in rows]).reshape(n, 4, LAYERS, 1 + P)
    A = np.array([r["above"] for r in rows]).reshape(n, 4, LAYERS, 1 + P)
    out = {"events": n, "decided_per_event": float(np.mean([r["decided"] for r in rows])), "policies": []}
    for k in range(P):
        pol = {"selected_per_event": float(np.mean([r["selected"][k] for r in rows])),
               "tagged_per_event": float(np.mean([r["tagged"][k] for r in rows])), "calorimeters": {}, "tracker": {}}
        for c, name in enumerate(CALO):
            cal = {}
            for q, X in (("energy", E), ("cells", C), ("cells above threshold", A)):
                tot = X[:, c, :, 0]
                left = X[:, c, :, 1 + k]
                cal[q] = {"all layers": ratio((tot - left).sum(axis=1), tot.sum(axis=1))}
                for g, lo, hi in GROUPS:
                    cal[q][g] = ratio((tot - left)[:, lo:hi + 1].sum(axis=1), tot[:, lo:hi + 1].sum(axis=1))
            pol["calorimeters"][name] = cal
        names = sorted({t for r in rows for t in r["tracker"]})
        for t in names:
            tot = [r["tracker"].get(t, [0, 0, 0])[0] for r in rows]
            lost = [r["tracker"].get(t, [0, 0, 0])[1 + k] for r in rows]
            pol["tracker"][t] = ratio(lost, tot)
        pol["tracker hits, all"] = ratio([sum(v[1 + k] for v in r["tracker"].values()) for r in rows],
                                         [sum(v[0] for v in r["tracker"].values()) for r in rows])
        pol["truth particles"] = ratio([r["truth"][1 + k] for r in rows], [r["truth"][0] for r in rows])
        out["policies"].append(pol)
    return out


def show(name, s, limits):
    print(f"== {name}: {s['events']} events, {s['decided_per_event']:.0f} decisions per event")
    for k, pol in enumerate(s["policies"]):
        print(f"policy {k} (frozen for {limits[k] if k < len(limits) else '?'}): selected {pol['selected_per_event']:.0f}, tagged {pol['tagged_per_event']:.0f} tracks per event")
        f = lambda x: f"{x['share']:.2e}±{x['se']:.1e}"
        for c, cal in pol["calorimeters"].items():
            for q, v in cal.items():
                print(f"  {c:12} {q:22} all {f(v['all layers'])}; " + ", ".join(f"{g} {f(v[g])}" for g, _, _ in GROUPS))
        print(f"  tracker hits {f(pol['tracker hits, all'])}; " + ", ".join(f"{t} {f(v)}" for t, v in pol["tracker"].items() if v["lost"] > 0))
        print(f"  truth particles {f(pol['truth particles'])} ({pol['truth particles']['lost']:.0f} of {pol['truth particles']['total']:.0f})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+", help="name=dir[,dir]")
    ap.add_argument("--limits", default="1e-4,3e-4")
    ap.add_argument("--json")
    a = ap.parse_args()
    limits = a.limits.split(",")
    out, everything = {}, []
    for spec in a.dirs:
        name, dirs = spec.split("=", 1)
        rows = load(dirs.split(","))
        if not rows:
            raise SystemExit(f"no events in {dirs}")
        everything += rows
        out[name] = summary(rows)
        show(name, out[name], limits)
    if len(a.dirs) > 1:
        out["all"] = summary(everything)
        show("all", out["all"], limits)
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
