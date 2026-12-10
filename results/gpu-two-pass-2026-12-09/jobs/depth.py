"""Energy and cells by depth (polygon-face distance) and by distance to the axis: depth.py <dir> <ref tags,> <cand tags,>"""
import sys
import awkward as ak, numpy as np, uproot
C = "ECalBarrelCollection"
DB = np.array([0, 20, 40, 60, 80, 100, 130, 160, 200, 400.]); RB = np.array([0, 5, 10, 20, 35, 60, 120, 1e9])
def load(n):
    t = uproot.open(f"{sys.argv[1]}/{n}/out.edm4hep.root")["events"]; ks = t.keys(recursive=True)
    g = lambda s: t[[k for k in ks if k.endswith(C + s) and k.count("/") <= 2][0]].array()
    e = ak.values_astype(g(".energy"), np.float64) * 1e3; x, y, z = (ak.values_astype(g(".position." + c), np.float64) for c in "xyz")
    ev = np.repeat(np.arange(len(e)), ak.num(e)); n_ = len(e)
    E, X, Y, Z = (np.asarray(ak.flatten(a)) for a in (e, x, y, z))
    # distance from the beam line to the face of the 16-sided barrel
    phi = np.arctan2(Y, X); w = 2 * np.pi / 16; best = None
    off = np.round(phi / w) * w; r = np.hypot(X, Y) * np.cos(phi - off)
    s = np.bincount(ev, E, n_); s[s == 0] = 1
    # axis: median-like centre, energy-weighted with power 1 after one pass within 30 mm
    R = np.sqrt(X * X + Y * Y + Z * Z); u = np.stack([X / R, Y / R, Z / R])
    m = np.stack([np.bincount(ev, E * q, n_) for q in u]) / s
    for k in range(4):
        m /= np.sqrt((m ** 2).sum(0)) + 1e-30
        d = R * np.sqrt(((u - m[:, ev]) ** 2).sum(0)); W = E * (d < (60, 30, 20, 20)[k])
        q = np.bincount(ev, W, n_); m = np.where(q > 0, np.stack([np.bincount(ev, W * c, n_) for c in u]) / np.where(q > 0, q, 1), m)
    m /= np.sqrt((m ** 2).sum(0)) + 1e-30; d = R * np.sqrt(((u - m[:, ev]) ** 2).sum(0))
    r0 = r.min() if r.size else 0
    def h(v, b, wt): return np.stack([np.bincount(ev[(v >= lo) & (v < hi)], None if wt is None else wt[(v >= lo) & (v < hi)], n_) for lo, hi in zip(b[:-1], b[1:])], 1).astype(float)
    return r, (h(r - 1250, DB, E), h(r - 1250, DB, None), h(d, RB, E), h(d, RB, None)), r0
def many(tags):
    L = [load(t) for t in tags.split(",")]; print(tags, "min face distance", [round(l[2], 1) for l in L], "max", [round(l[0].max(), 1) for l in L])
    return [np.concatenate([l[1][i] for l in L]) for i in range(4)]
a, b = many(sys.argv[2]), many(sys.argv[3])
for name, i, B in (("E by depth", 0, DB), ("cells by depth", 1, DB), ("E by distance", 2, RB), ("cells by distance", 3, RB)):
    print(name); tot = a[i].sum(1).mean()
    for k in range(a[i].shape[1]):
        p, q = a[i][:, k], b[i][:, k]
        if p.mean() > 0: print("   %4g-%4g mm share %5.1f%%  %+6.2f (%.2f)%%" % (B[k], B[k + 1], 100 * p.mean() / tot, 100 * (q.mean() / p.mean() - 1), 100 * np.hypot(p.std() / p.mean() / len(p) ** .5, q.std() / q.mean() / len(q) ** .5)))
