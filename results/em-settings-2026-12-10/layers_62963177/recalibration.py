#!/usr/bin/env python3
"""Single-particle response of the arm `apply` after one scale factor per calorimeter (docs/benchmarks/em_settings.md).
  recalibration.py <bench directory> <directory with golden.*.npz and gun_*.npz of bench/jobs/em_layers_node.sh>"""
import os, sys
import numpy as np
sys.path.insert(0, sys.argv[1])
from em_layers import resampled, spread
load = lambda name: np.load(os.path.join(sys.argv[2], name))["energy"].sum(2)
ttbar = {a: load("golden.%s.npz" % a).sum(0) for a in ("ref", "apply")}
for end, ie, ih, w in (("b", 0, 2, 2.05), ("e", 1, 3, 1.98)):     # weights of the HCal from `em_layers.py response`
    gun = {(p, a): load("gun_%s_%s.%s.npz" % (p, end, a)) for p in ("em_5", "em_50", "pip_10", "pip_50") for a in ("ref", "apply")}
    def width(p, a, se=1, sh=1, i=slice(None)):
        d = gun[p, a][i]
        return spread(se * d[:, ie] + sh * w * d[:, ih])
    se = width("em_50", "ref")[0] / width("em_50", "apply")[0]
    lo, hi = 0.8, 1.3
    for _ in range(50):
        sh = (lo + hi) / 2
        lo, hi = (lo, sh) if width("pip_50", "apply", se, sh)[0] > width("pip_50", "ref")[0] else (sh, hi)
    for name, (x, y) in {"factors from ttbar": [ttbar["ref"][c] / ttbar["apply"][c] for c in (ie, ih)], "factors from 50 GeV e- and pi+": (se, sh)}.items():
        print("%s, %s: ECal %.4f, HCal %.4f" % ("barrel" if end == "b" else "endcap", name, x, y))
        for p in ("em_5", "em_50", "pip_10", "pip_50"):
            def numbers(i):
                r, c = width(p, "ref", i=i), width(p, "apply", x, y, i)
                return 100 * (c[0] / r[0] - 1), c[1] / r[1]
            v, e = numbers(slice(None)), resampled(numbers, len(gun[p, "ref"]))   # the factors stay fixed
            print("  %-7s response %+.2f(%.2f) %%, width ratio %.3f(%.3f)" % (p, v[0], e[0], v[1], e[1]))
