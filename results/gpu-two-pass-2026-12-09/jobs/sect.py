"""Second-pass calorimeter sums by retarded time of the contribution (cell position): sect.py <n events> <dir>:<per file>..."""
import sys
import awkward as ak, numpy as np, uproot
N = int(sys.argv[1]); TB = np.array([-1e9, 5, 10, 15, 20, 25, 25.5, 50, 1e12]); res = []
for a in sys.argv[2:]:
    d, per = a.rsplit(":", 1); per = int(per); out = {}
    for p in range(N // per):
        f = uproot.open(f"{d}/p{p}/out.edm4hep.root" if per > 64 else f"{d}/p{p:02d}/out.edm4hep.root")["events"]; ks = f.keys(recursive=True)
        num = ak.to_numpy(ak.flatten(f["EventHeader/EventHeader.eventNumber"].array())); num = num - num.min() + p * per
        for C in ("ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"):
            g = lambda s: f[[k for k in ks if k.endswith(C + s) and k.count("/") <= 2][0]].array()
            x, y, z, b, e = (g(".position." + c) for c in "xyz"), None, None, g(".contributions_begin"), g(".contributions_end")
            x, y, z = x
            r = np.sqrt(ak.values_astype(x, np.float64) ** 2 + ak.values_astype(y, np.float64) ** 2 + ak.values_astype(z, np.float64) ** 2)
            ce, ct = g("Contributions.energy"), g("Contributions.time"); n = ak.values_astype(e, np.int64) - ak.values_astype(b, np.int64)
            assert ak.all(ak.sum(n, axis=1) == ak.num(ce)) and ak.all(b[ak.num(b) > 0][:, 0] == 0)
            ev = np.repeat(np.arange(len(ce)), ak.to_numpy(ak.num(ce))); cell = np.repeat(np.arange(ak.sum(ak.num(x))), ak.to_numpy(ak.flatten(n)))
            t = ak.to_numpy(ak.flatten(ct)).astype(float) - np.repeat(ak.to_numpy(ak.flatten(r)), ak.to_numpy(ak.flatten(n))) / 299.792458
            E = ak.to_numpy(ak.flatten(ce)).astype(float) * 1e3; cev = np.repeat(np.arange(len(x)), ak.to_numpy(ak.num(x)))
            H = np.stack([np.bincount(ev[(t >= lo) & (t < hi)], E[(t >= lo) & (t < hi)], len(ce)) for lo, hi in zip(TB[:-1], TB[1:])], 1)
            w = t < 25; Ew = np.bincount(cell[w], E[w], len(cev)); cut = .05 if "ECal" in C else .25
            q = np.stack([np.bincount(ev[w], E[w], len(ce)), np.bincount(cev[Ew > 0], None, len(ce)), np.bincount(cev[Ew > cut], None, len(ce)), np.bincount(ev[w], None, len(ce))], 1)
            for k, m in enumerate(num): out[(C, int(m))] = np.concatenate([q[k], H[k]])
    res.append(out)
rng = np.random.default_rng(1); w = rng.multinomial(N, np.ones(N) / N, 500)
for C in ("ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"):
    M = [np.array([o[(C, i)] for i in range(N)]) for o in res]; print(C, "within 25 ns: E, cells, cells above cut, steps")
    for m in M[1:]:
        v = 100 * (m[:, :4].mean(0) / M[0][:, :4].mean(0) - 1); s = 100 * np.std((w @ m[:, :4]) / (w @ M[0][:, :4]), axis=0); print("   " + "  ".join("%+.2f(%.2f)" % z for z in zip(v, s)))
    tot = M[0][:, 4:].sum(); print("   energy share by time bin, % of reference", TB[1:-1]); [print("   " + " ".join("%8.3f" % (100 * z) for z in m[:, 4:].sum(0) / tot)) for m in M]
