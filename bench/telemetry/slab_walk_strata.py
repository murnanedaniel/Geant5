#!/usr/bin/env python3
"""Jumps of the walk against a control at equal start difference.

  slab_walk_strata.py residual_walk.json residual_<control>.json [--json out.json]

The files come from slab_walk_residual.py. A class is a decade of the start difference in position and one in direction.
In each class the jumps of both arms are shared in proportion to their flights; the statistic is the sum over the classes
of the walk's jumps minus its share (as in a Cochran-Mantel-Haenszel test). Flights without a start difference cannot jump
and are left out. The p value is two-sided, from 20,000 exchanges of the arms within events. Photons decide; neutrons are
reported.
"""
import argparse
import json

import numpy as np

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("walk")
ap.add_argument("control")
ap.add_argument("--json")
a = ap.parse_args()
w, c = ({r["event"]: r for r in json.load(open(f))} for f in (a.walk, a.control))
ev = sorted(w)
assert ev == sorted(c), "not the same events"
out = {}
for p in ("gamma", "neutron"):
    keys = sorted({k for d in (w, c) for e in ev for k in d[e][p]["flights_2d"] if not k.startswith("0,")})
    if not keys:
        continue
    F, J = (np.array([[[d[e][p][n].get(k, 0) for k in keys] for e in ev] for d in (w, c)], float) for n in ("flights_2d", "jumps_2d"))
    swap = np.vstack([np.zeros(len(ev), bool), np.random.default_rng(20261209).random((20000, len(ev))) < 0.5]).astype(float)
    fw, jw = (x[0].sum(0) + swap @ (x[1] - x[0]) for x in (F, J))
    f, j = F.sum((0, 1)), J.sum((0, 1))
    excess = (jw - fw * (j / np.maximum(f, 1))).sum(1)
    both = (F[0].sum(0) > 0) & (F[1].sum(0) > 0)
    share = fw[0] * (j / np.maximum(f, 1))
    r = out[p] = {"p": float((np.abs(excess[1:]) >= abs(excess[0]) - 1e-9).mean()), "jumps_walk": float(jw[0].sum()), "expected_walk": float(share.sum()),
                  "jumps_control": float(J[1].sum()), "expected_control": float((F[1].sum(0) * j / np.maximum(f, 1)).sum()),
                  "jumps_in_common_classes": [float(J[0].sum(0)[both].sum()), float(J[1].sum(0)[both].sum())],
                  "classes": {k: [int(F[0, :, i].sum()), int(J[0, :, i].sum()), int(F[1, :, i].sum()), int(J[1, :, i].sum())] for i, k in enumerate(keys)}}
    print("%s: jumps of the walk %d, its share %.1f; control %d, share %.1f; in classes of both arms %d, %d; p = %.4f" % (
        p, r["jumps_walk"], r["expected_walk"], r["jumps_control"], r["expected_control"], *r["jumps_in_common_classes"], r["p"]))
    for k, v in r["classes"].items():
        if v[1] + v[3] >= 5:
            print("   position, direction 1e(%s): walk %d flights %d jumps, control %d flights %d jumps" % (k, *v))
if a.json:
    json.dump(out, open(a.json, "w"), indent=1)
