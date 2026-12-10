import sys, glob, numpy as np, uproot, awkward as ak
def load(d):
    o = []
    for p in sorted(glob.glob(d + "/*/edm4hep.root")):
        t = uproot.open(p)["events"]; g = lambda s: ak.to_numpy(ak.flatten(t["MCParticles/MCParticles." + s].array())).astype(float)
        px, py, pz = g("momentum.x"), g("momentum.y"), g("momentum.z"); m = g("mass")
        o.append(np.stack([g("PDG"), g("generatorStatus"), np.sqrt(px**2 + py**2 + pz**2 + m**2) - m, np.hypot(g("vertex.x"), g("vertex.y")), np.abs(g("vertex.z")), g("simulatorStatus")]))
    return np.concatenate(o, 1)
a, b, c = (load(x) for x in sys.argv[1:4])
def row(n, f): print("%-34s ref %9.2f  seed %+7.2f  merged %+7.2f per event" % (n, f(a).sum() / 256, (f(b).sum() - f(a).sum()) / 256, (f(c).sum() - f(a).sum()) / 256))
row("generator", lambda x: x[1] != 0); s = lambda x: x[1] == 0; row("simulated", s)
for n, q in (("e-", 11), ("e+", -11), ("gamma", 22), ("n", 2112), ("p", 2212), ("pi+-", None)): row("  " + n, lambda x: s(x) & ((x[0] == q) if q else (abs(x[0]) == 211)))
E = [0, 1e-4, 1e-3, 1e-2, 1e-1, 1, 1e5]
for q in (11, 22):
    for l, h in zip(E[:-1], E[1:]): row(f"  pdg {q} {l*1e3:g}-{h*1e3:g} MeV", lambda x: s(x) & (x[0] == q) & (x[2] >= l) & (x[2] < h))
for l, h in ((0, 200), (200, 700), (700, 1100), (1100, 1250), (1250, 1e5)): row(f"  r {l}-{h}", lambda x: s(x) & (x[3] >= l) & (x[3] < h))
for l, h in ((0, 1000), (1000, 2000), (2000, 3050), (3050, 1e6)): row(f"  z {l}-{h}", lambda x: s(x) & (x[4] >= l) & (x[4] < h))
for bit in range(22, 32): row(f"  sim bit {bit}", lambda x: s(x) & ((x[5].astype(np.int64) >> bit) & 1 == 1))
