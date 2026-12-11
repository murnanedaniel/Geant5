"""Made after seeing the result: cells of layer 1 below twice the threshold, split at the threshold. Changes no verdict."""
import json, os, sys
import numpy as np
sys.path.insert(0, "/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9/emsnap/bench")
from em_layers import shift, CALO, GROUPS
L1 = GROUPS[0][1]
assert GROUPS[0][1] == GROUPS[0][2], GROUPS
runs = open("/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gate/ref_runs.txt").read().split()
L = os.environ["PSCRATCH"] + "/geant5_wp9/gate_born2/layers_%s_%s.npz"
d = {}
for arm in ("ref", "cand"):
    f = [np.load(L % (r, arm)) for r in runs]
    d[arm] = {k: np.concatenate([x[k] for x in f]) for k in ("cells", "above", "low", "below", "energy")}
a, b = d["ref"], d["cand"]
out = {}
for c, n in enumerate(CALO):
    g = lambda x: {"cells, all": x["cells"][:, c].sum(1), "layer 1, below threshold": x["cells"][:, c, L1] - x["above"][:, c, L1],
                   "layer 1, one to two thresholds": x["low"][:, c, 0] - (x["cells"][:, c, L1] - x["above"][:, c, L1]), "layer 1, below two thresholds": x["low"][:, c, 0],
                   "cells below threshold": (x["cells"][:, c] - x["above"][:, c]).sum(1), "energy below threshold (GeV)": x["below"][:, c, 1], "cells above threshold": x["above"][:, c].sum(1)}
    ga, gb = g(a), g(b)
    print(n)
    for k in ga:
        s = shift(ga[k], gb[k]); dm = gb[k].mean() - ga[k].mean(); share = 100 * dm / a["energy"][:, c].sum(1).mean()
        out[n + ", " + k] = [float(s[0]), float(s[1]), float(ga[k].mean()), float(dm)]
        print("  %-34s %+.4f +- %.4f %%  ref/event %.6g  change/event %+.4g  |s|-3e=%.3f |s|-4e=%.3f%s" % (k, *s, ga[k].mean(), dm, abs(s[0]) - 3 * s[1], abs(s[0]) - 4 * s[1], "  = %+.4f%% of calorimeter energy" % share if "energy" in k else ""))
json.dump(out, open(os.path.dirname(os.path.abspath(__file__)) + "/split_layer1.json", "w"), indent=1)
