#!/usr/bin/env python3
"""Do the position differences between stock and slab walk jump like those between stock and nudged stock?

  slab_walk_jumps.py divergence_walk.json divergence_nudge.json [--json out.json]

Rule, fixed before the test ran. Both files come from slab_walk_divergence.py and hold the same events. Four tests:
  rate    jumps per point before the first difference, in the four classes of slab_walk_divergence.py, summed with the
          points of each class as weights (observed minus expected from the common rate of the class)
  size    mean of log10(to / max(from, floor)) over the jumps
  kind    table of class, particle and process of the jumps: chi-square against the common distribution
  first   process of the first point that differs: chi-square in the same way
The p value is that of 20,000 random exchanges of the two arms within an event, two-sided for rate and size. The walk
looks like the control if no p value is below 0.05 / 4. Otherwise: DIFFERENT, exit code 1.
A fifth check is absolute: a flight of the walk that starts exactly where the flight of stock starts must end within
1e-7 mm of it ("fresh" points). One that does not is a defect of the walk, whatever the control does: DEFECT, exit code 3.
Only points with a difference before them, or at the start of a new track, count as chances for a jump.
A test with fewer than 20 jumps in either arm says little: the verdict is then TOO FEW, exit code 2.
"""
import argparse
import json
import sys

import numpy as np

FLOOR = 1e-9
CLASSES = ["same_low", "same_high", "new_low", "new_high"]


def load(path):
    out = {}
    for row in json.load(open(path)):
        pts = np.array([[row[p]["points"].get(c, 0) for c in CLASSES] for p in ("gamma", "neutron")], float).ravel()
        jumps = [(p + ":" + j["class"], j["process"], np.log10(j["to_mm"] / max(j["from_mm"], FLOOR)))
                 for p in ("gamma", "neutron") for j in row[p]["jumps"] if j["class"] in CLASSES]
        first = [p + ":" + (row[p]["stock"].split()[2] if len(row[p]["stock"].split()) > 5 else "end")
                 for p in ("gamma", "neutron") if row[p]["stock"]]
        fresh = [(row[p]["points"].get("fresh", 0), row[p].get("max_fresh_mm", 0.0)) for p in ("gamma", "neutron")]
        out[row["event"]] = (pts, jumps, first, fresh)
    return out


def counts(items, keys):
    v = np.zeros(len(keys))
    for i in items:
        v[keys[i]] += 1
    return v


def chi2(a, b):
    """a, b: (..., kinds). Pearson chi-square of the 2 x kinds table."""
    na, nb, t = a.sum(-1, keepdims=True), b.sum(-1, keepdims=True), a + b
    n = np.maximum(na + nb, 1)
    ea, eb = t * na / n, t * nb / n
    with np.errstate(divide="ignore", invalid="ignore"):
        return (np.where(ea > 0, (a - ea) ** 2 / ea, 0) + np.where(eb > 0, (b - eb) ** 2 / eb, 0)).sum(-1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("walk")
    ap.add_argument("nudge")
    ap.add_argument("--json")
    a = ap.parse_args()
    w, n = load(a.walk), load(a.nudge)
    assert sorted(w) == sorted(n), "not the same events"
    ev = sorted(w)
    strata = {p + ":" + c: i for i, (p, c) in enumerate((p, c) for p in ("gamma", "neutron") for c in CLASSES)}
    kinds = {k: i for i, k in enumerate(sorted({j[:2] for d in (w, n) for e in ev for j in d[e][1]}))}
    firsts = {k: i for i, k in enumerate(sorted({f for d in (w, n) for e in ev for f in d[e][2]}))}
    # one row per event and arm: points and jumps per class, sum of sizes, kinds, first differences
    P, J, S, K, F = [], [], [], [], []
    for d in (w, n):
        P.append([d[e][0] for e in ev]); J.append([counts([j[0] for j in d[e][1]], strata) for e in ev])
        S.append([[sum(j[2] for j in d[e][1])] for e in ev]); K.append([counts([j[:2] for j in d[e][1]], kinds) for e in ev])
        F.append([counts(d[e][2], firsts) for e in ev])
    P, J, S, K, F = (np.array(x, float) for x in (P, J, S, K, F))
    rng = np.random.default_rng(20261209)
    swap = np.vstack([np.zeros(len(ev), bool), rng.random((20000, len(ev))) < 0.5]).astype(float)

    def arms(x):   # (2, events, k) -> sums of each arm for every exchange
        d = x[1] - x[0]
        return x[0].sum(0) + swap @ d, x[1].sum(0) - swap @ d
    (pw, pn), (jw, jn), (sw, sn), (kw, kn), (fw, fn) = (arms(x) for x in (P, J, S, K, F))
    common = (J.sum((0, 1)) / np.maximum(P.sum((0, 1)), 1))
    stat = {"rate": np.abs((jw - pw * common).sum(1) - (jn - pn * common).sum(1)),
            "size": np.abs(sw[:, 0] / np.maximum(jw.sum(1), 1) - sn[:, 0] / np.maximum(jn.sum(1), 1)),
            "kind": chi2(kw, kn), "first": chi2(fw, fn)}
    p = {k: float((v[1:] >= v[0] - 1e-12).mean()) for k, v in stat.items()}
    out = {"events": len(ev), "p": p, "classes": {}, "jumps": {"walk": int(jw[0].sum()), "nudge": int(jn[0].sum())},
           "expected_at_common_rate": {"walk": float((pw[0] * common).sum()), "nudge": float((pn[0] * common).sum())},
           "mean_log10_size": {"walk": float(sw[0, 0] / max(jw[0].sum(), 1)), "nudge": float(sn[0, 0] / max(jn[0].sum(), 1))},
           "kinds": {"%s %s" % k: [int(kw[0, i]), int(kn[0, i])] for k, i in kinds.items()},
           "first": {k: [int(fw[0, i]), int(fn[0, i])] for k, i in firsts.items()}}
    print("%-20s %12s %7s %12s %7s" % ("class", "points walk", "jumps", "points nudge", "jumps"))
    for c, i in strata.items():
        out["classes"][c] = {"walk": [int(pw[0, i]), int(jw[0, i])], "nudge": [int(pn[0, i]), int(jn[0, i])]}
        print("%-20s %12d %7d %12d %7d" % (c, pw[0, i], jw[0, i], pn[0, i], jn[0, i]))
    print("jumps %(walk)d walk, %(nudge)d nudge" % out["jumps"], "| expected at the common rate %(walk).1f, %(nudge).1f" % out["expected_at_common_rate"],
          "| mean log10 size %(walk).2f, %(nudge).2f" % out["mean_log10_size"])
    for k in ("kinds", "first"):
        print(k + " (walk, nudge):", ", ".join("%s %d, %d" % (n_, *v) for n_, v in out[k].items()))
    print("p values:", ", ".join("%s %.4f" % x for x in p.items()))
    out["fresh"] = {m: {"points": sum(f[0] for e in ev for f in d[e][3]), "largest_mm": max(f[1] for e in ev for f in d[e][3])}
                    for m, d in (("walk", w), ("nudge", n))}
    print("fresh points: walk %d, largest difference %.2g mm | nudge %d, %.2g mm" % (
        *out["fresh"]["walk"].values(), *out["fresh"]["nudge"].values()))
    defect = out["fresh"]["walk"]["largest_mm"] > 1e-7
    few = min(out["jumps"].values()) < 20
    bad = min(p.values()) < 0.05 / 4
    out["verdict"] = "DEFECT" if defect else "DIFFERENT" if bad else "TOO FEW" if few else "LIKE THE CONTROL"
    print(out["verdict"])
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    return 3 if defect else 1 if bad else 2 if few else 0


if __name__ == "__main__":
    sys.exit(main())
