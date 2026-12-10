"""First stored contribution in DDCaloDigi (k4GaudiPandora 1f04be1a, DDCaloDigi.cc:378,391 ECal, :682,696 HCal). Real digitiser of the reco image, smearing off,
on the same stock Geant4 events with the contributions as stored and in time order. digiproof.py <out_stored> <out_time>"""
import sys, awkward as ak, numpy as np, uproot
NEV = 256; STEP = 32; shown = 0; T = {}
fs = [uproot.open(f)["events"] for f in sys.argv[1:3]]
keys = [{k.split("/")[-1] if "_from" not in k and "_to" not in k else k.split("/")[-1]: k for k in t.keys(recursive=True)} for t in fs]
def g(i, s, a): return fs[i][keys[i][s]].array(entry_start=a, entry_stop=a + STEP)
flat = lambda x: ak.to_numpy(ak.flatten(x))
def sim(i, C, a):
    b, e = g(i, C + ".contributions_begin", a), g(i, C + ".contributions_end", a); n = flat(e - b).astype(int); c = C + "Contributions"
    x = np.sqrt(sum(flat(g(i, C + ".position." + k, a)).astype("f4") ** 2 for k in "xyz")); t, q = flat(g(i, c + ".time", a)), flat(g(i, c + ".energy", a)).astype(float); assert n.sum() == len(t)
    ev = np.repeat(np.arange(STEP), ak.to_numpy(ak.num(b))); return n, x / 300 - .1, t, q, flat(g(i, C + ".cellID", a)), ev
for a in range(0, NEV, STEP):
    for C, thr in (("ECalBarrelCollection", 5e-5), ("ECalEndcapCollection", 5e-5), ("HCalBarrelCollection", 2.5e-4), ("HCalEndcapCollection", 2.5e-4)):
        S = [sim(i, C, a) for i in (0, 1)]; D = []
        for i in (0, 1):
            n, dt, t, q, cid, ev = S[i]; cnt = ak.num(g(i, "digi" + C + ".cellID", a)); de = np.zeros(len(n)); m = len(n)
            dev = np.repeat(np.arange(STEP), ak.to_numpy(cnt)); code = lambda e, c: (e.astype("u8") << np.uint64(58)) ^ c.astype("u8"); o = np.argsort(code(ev, cid)); ks = code(ev, cid)[o]; assert (np.diff(ks) > 0).all()
            kd = code(dev, flat(g(i, "digi" + C + ".cellID", a))); j = np.searchsorted(ks, kd); assert (ks[j] == kd).all(); de[o[j]] = flat(g(i, "digi" + C + ".energy", a)); D.append(de)
        n, dt, t, q, cid, ev = S[0]; keep = n > 0; cell = np.repeat(np.arange(len(n)), n); first = np.cumsum(n) - n; w = t - dt[cell]; early = (w > -1) & (w < 10)
        s = np.bincount(cell, q * early, len(n)); lf = np.zeros(len(n), bool); lf[keep] = ~early[first[keep]]; has = np.bincount(cell, early, len(n)) > 0; e1 = np.zeros(len(n)); e1[keep] = q[first[keep]]
        tmin = np.full(len(n), np.inf); np.minimum.at(tmin, cell, np.where(early | (np.arange(len(t)) == first[cell]), w, np.inf)); ok = (tmin > -1) & (tmin < 10)
        rule = np.where((s + lf * e1 > thr) & ok, s + lf * e1, 0); clean = np.where(s > thr, s, 0); both = (D[0] > 0) & ~lf; cal = np.median(D[0][both] / s[both])
        assert (ev == S[1][5]).all() and (cid == S[1][4]).all()
        r = T.setdefault(C, np.zeros(12)); ratio = D[0] / cal; layerok = np.ones(len(n), bool)
        r += [len(n), keep.sum(), lf.sum(), (lf & has).sum(), D[0].sum(), D[1].sum(), (D[0] > 0).sum(), (D[1] > 0).sum(), rule.sum(), clean.sum(), (e1 * (lf & has)).sum(), ((D[0] > 0) != (rule > 0)).sum() + ((D[1] > 0) != (clean > 0)).sum()]
        if C == "HCalBarrelCollection" and shown < 2:
            for i in np.flatnonzero(lf & has & (n >= 3) & (n <= 5) & (e1 > 2 * s) & (s > thr))[:1]:
                shown += 1; same = np.flatnonzero(cid == cid[i]); print("event %d cell 0x%x, dt %.2f ns; stored contributions (time - dt [ns], energy [MeV]):" % (a + ev[i], cid[i], dt[i]), [(round(float(w[first[i] + k]), 2), round(1e3 * q[first[i] + k], 4)) for k in range(n[i])])
                k = cal; print("   inside -1..10 ns: %.4f MeV, first contribution (late): %.4f MeV, calibration %.4f\n   digitised as stored %.5f GeV = calibration x %.4f MeV; in time order %.5f GeV = calibration x %.4f MeV" % (1e3 * s[i], 1e3 * e1[i], k, D[0][i], 1e3 * D[0][i] / k, D[1][i], 1e3 * D[1][i] / k))
print("\n%-22s %10s %16s %26s %22s %22s %22s %12s" % ("collection", "cells/ev", "first late", "first late, others in", "digi energy, time ord", "digi cells, time ord", "formula energy", "mismatch"))
for C, r in T.items(): print("%s: of the digitised cells, %.2f%% count a late first contribution" % (C, 100 * r[3] / r[6]))
for C, r in T.items(): print("%-22s %10.1f %15.2f%% %25.2f%% %+21.3f%% %+21.3f%% %+21.3f%% %12d" % (C, r[0] / NEV, 100 * r[2] / r[0], 100 * r[3] / r[0], 100 * (r[5] / r[4] - 1), 100 * (r[7] / r[6] - 1), 100 * (r[9] / r[8] - 1), r[11]))
