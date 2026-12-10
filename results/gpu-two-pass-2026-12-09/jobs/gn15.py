import sys, numpy as np, uproot, awkward as ak, os
d = sys.argv[1]; R = {}
for n in ("g4", "g4ng", "cel", "celgn"):
    p = f"{d}/{n}/out.edm4hep.root"
    if not os.path.exists(p): continue
    try: t = uproot.open(p)["events"]
    except Exception: continue
    ks = t.keys(recursive=True); C = "ECalBarrelCollection"; g = lambda s: t[[k for k in ks if k.endswith(C + s) and k.count("/") <= 2][0]].array()
    E = ak.to_numpy(ak.sum(g("Contributions.energy") * 1e3, axis=1)); tm = g("Contributions.time"); L = ak.to_numpy(ak.sum(g("Contributions.energy")[tm > 25] * 1e3, axis=1)); 
    h = t[[k for k in ks if k.endswith("HCalBarrelCollection.energy")][0]].array()
    R[n] = np.stack([E, L, E - L, ak.to_numpy(ak.num(g(".energy"))), ak.to_numpy(ak.sum(h, axis=1)) * 1e3, ak.to_numpy(ak.num(h))]); print(n, len(E), "ECal E, later than 25 ns, earlier, cells, HCal E, HCal cells", R[n].mean(1).round(2), (R[n].std(1) / len(E) ** .5).round(2))
