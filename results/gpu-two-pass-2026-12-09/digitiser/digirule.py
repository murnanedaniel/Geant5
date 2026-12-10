"""HCal energy of the DDCaloDigi time cut (simple timing cut, threshold 0.25 MeV, no smearing or pixel effects) for several orders of the contributions of a cell. digirule.py <file>..."""
import sys, awkward as ak, numpy as np, uproot
TOT = {}
for f in sys.argv[1:]:
    t = uproot.open(f)["events"]; ks = t.keys(recursive=True); g = lambda s: t[[k for k in ks if k.split("/")[-1] == s][0]].array()
    for c in ("ECalBarrel", "HCalBarrel", "HCalEndcap"):
        C = c + "Collection"; b = g(C + ".contributions_begin"); n = ak.to_numpy(ak.flatten(g(C + ".contributions_end") - b)).astype(int); nc = C + "Contributions"
        T, E = (ak.to_numpy(ak.flatten(g(nc + s))).astype(float) for s in (".time", ".energy")); assert n.sum() == len(T), (n.sum(), len(T))
        x = np.sqrt(sum(ak.to_numpy(ak.flatten(g(C + ".position." + a))).astype(float) ** 2 for a in "xyz")); keep = n > 0; n, x = n[keep], x[keep]
        cell = np.repeat(np.arange(len(n)), n); first = np.concatenate([[0], np.cumsum(n)[:-1]]); dt = x / 300 - .1; late = T - dt[cell] >= 10; N = len(n)
        early = np.bincount(cell, E * ~late, N); lf = late[first]; has = np.bincount(cell, ~late, N) > 0; full = np.bincount(cell, E, N); thr = 2.5e-4 if c[0] == "H" else 5e-5
        out = {"as stored": (early + lf * E[first]) * has, "in-window first": early * has, "one sum": full * has}
        for k, v in out.items(): w = v > thr; TOT.setdefault((c, k), []).append((v[w].sum(), w.sum())); 
        TOT.setdefault((c, "cells with a late first contribution and others in time"), []).append((E[first][lf & has].sum(), (lf & has).sum()))
for (c, k), v in TOT.items(): s = np.sum(v, 0); r = np.sum(TOT[(c, "as stored")], 0); print("%-11s %-58s energy %+.3f%% cells %+.3f%%" % (c, k, 100 * (s[0] / r[0] - (k[0] != "c")), 100 * (s[1] / r[1] - (k[0] != "c"))))
