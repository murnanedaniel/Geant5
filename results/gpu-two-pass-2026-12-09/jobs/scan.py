"""Celeritas against Geant4 per configuration: scan.py <dir> <ref tag pattern> <cand tag pattern> <value>... ({} is the value)"""
import sys
import awkward as ak, numpy as np, uproot
d, A, B = sys.argv[1:4]; C = "ECalBarrelCollection"
def load(n):
    t = uproot.open(f"{d}/{n}/out.edm4hep.root")["events"]; ks = t.keys(recursive=True)
    g = lambda s: t[[k for k in ks if k.endswith(C + s) and k.count("/") <= 2][0]].array()
    e = g(".energy") * 1e3; c = g("Contributions.energy") * 1e3; nc = g(".contributions_end") - ak.values_astype(g(".contributions_begin"), np.int64)
    r = {"E": ak.sum(e, axis=1), "cells": ak.num(e), ">50keV": ak.sum(e > .05, axis=1), "steps": ak.num(c)}
    for a, b in ((0, .003), (.003, .03), (.03, .1), (.1, 1e9)): r[f"steps {a:g}-{b:g}"] = ak.sum((c >= a) & (c < b), axis=1)
    r["1-step cells"] = ak.sum(nc == 1, axis=1)
    return {k: np.asarray(v, float) for k, v in r.items()}
for v in sys.argv[4:]:
    try: a, b = load(A.format(v)), load(B.format(v))
    except Exception as x: print("==", v, "missing", str(x)[:80]); continue
    print("==", v, len(a["E"]), len(b["E"]), "ref E %.2f MeV cells %.1f" % (a["E"].mean(), a["cells"].mean()))
    print("   " + "  ".join("%s %+.2f(%.2f)" % (k, 100 * (b[k].mean() / a[k].mean() - 1), 100 * np.hypot(a[k].std() / a[k].mean() / len(a[k]) ** .5, b[k].std() / b[k].mean() / len(b[k]) ** .5)) for k in a))
