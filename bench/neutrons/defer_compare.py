#!/usr/bin/env python3
"""Prompt hits of a deferral run against a drop run (G5DeferStepAction Mode 0 and 1), event by event.

  defer_compare.py <defer edm4hep.root> <drop edm4hep.root> --limit NS

Every tracker hit and every calorimeter contribution of the drop run is looked up, by all stored values, in the
deferral run. The deferral run must hold all of them; its other hits must all have a retarded time t - r/c above
the limit (r: the hit position; for contributions, the step position). Exit 1 if either fails.
"""
import argparse, sys
import numpy as np
import uproot

C = 299.792458
ap = argparse.ArgumentParser()
ap.add_argument("defer"); ap.add_argument("drop"); ap.add_argument("--limit", type=float, required=True)
a = ap.parse_args()
fa, fb = uproot.open(a.defer)["events"], uproot.open(a.drop)["events"]
n = fa.num_entries
assert n == fb.num_entries, "event counts differ"
trackers = sorted(set(k.split("/")[0] for k in fa.keys() if k.endswith("Readout")))
calos = sorted(set(k.split("/")[0] for k in fa.keys() if k.endswith("CollectionContributions")))
ok = True
for coll, fields, pos in [(c, ["cellID", "eDep", "time", "position.x", "position.y", "position.z"], "position") for c in trackers] + \
                         [(c, ["energy", "time", "stepPosition.x", "stepPosition.y", "stepPosition.z"], "stepPosition") for c in calos]:
    br = [f"{coll}/{coll}.{f}" for f in fields]
    A = {f: fa[b].array(library="np") for f, b in zip(fields, br)}
    B = {f: fb[b].array(library="np") for f, b in zip(fields, br)}
    shared = missing = extra = extra_early = 0
    mint = np.inf
    for e in range(n):
        ka = np.stack([A[f][e].astype(np.float64) for f in fields], axis=1)
        kb = np.stack([B[f][e].astype(np.float64) for f in fields], axis=1)
        sa = {tuple(r) for r in ka}; sb = {tuple(r) for r in kb}
        shared += len(sa & sb); missing += len(sb - sa)
        ex = np.array(sorted(sa - sb)) if sa - sb else np.zeros((0, len(fields)))
        extra += len(ex)
        if len(ex):
            ti = fields.index("time"); px = fields.index(pos + ".x")
            tr = ex[:, ti] - np.sqrt((ex[:, px:px + 3] ** 2).sum(1)) / C
            mint = min(mint, tr.min())
            extra_early += int((tr <= a.limit - 1.0).sum())
    good = missing == 0 and extra_early == 0
    ok &= good
    print(f"{coll:36s} drop={shared + missing:9d} shared={shared:9d} missing_in_defer={missing:6d} "
          f"defer_only={extra:8d} defer_only_min_tret={mint:9.3f} ns defer_only_below_limit-1ns={extra_early} {'OK' if good else 'FAIL'}")
sys.exit(0 if ok else 1)
