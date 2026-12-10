"""Photon spectrum of the Celeritas Seltzer-Berger sampling (tables of brem_SB, bilinear in log energy and k/E, dielectric suppression), integrated numerically, against samples of G4SeltzerBergerModel."""
import numpy as np, glob, hashlib
D = "/tmp/sbcmp/out"; T = glob.glob("/tmp/g5_g4data_*/G4EMLOW*/brem_SB")[0]; print("tables", T)
MIG = 4 * np.pi * 2.8179403262e-13 * 3.8615926796e-11 ** 2; me = .51099895
def table(Z):
    s = open(f"{T}/br{Z}").read(); v = np.array(s.split(), float); ny, nx = int(v[1]), int(v[2]); y = v[3:3 + ny]; x = v[3 + ny:3 + ny + nx]; return x, y, v[3 + ny + nx:3 + ny + nx + nx * ny].reshape(nx, ny), hashlib.sha256(s.encode()).hexdigest()[:12]
def chi(t, E, q):
    x, y, v, _ = t; i = np.searchsorted(x, np.log(E), side="right") - 1; f = (np.log(E) - x[i]) / (x[i + 1] - x[i]); r = (1 - f) * v[i] + f * v[i + 1]; return np.interp(q, y, r), (1 - f) * v[i].max() + f * v[i + 1].max(), r.max()
tab = {}
for l in open(D + "/info.txt"):
    n, Z, E, cut, ne, xs = l.split(); Z = int(float(Z)); E, cut, ne = map(float, (E, cut, ne))
    if E >= 1000: continue
    t = tab.setdefault(Z, table(Z)); dens = MIG * ne * (E + me) ** 2; k = np.fromfile(f"{D}/{n}.f4", "f4").astype(float)
    pdf = lambda k: k / (k * k + dens) * chi(t, E, k / E)[0]
    ed = np.unique(np.concatenate([np.geomspace(cut, E, 25), [x for x in (.5, 1.) if cut < x < E]])); ed[0] = cut; ed[-1] = E; P = []
    for a, b in zip(ed[:-1], ed[1:]):
        g = np.geomspace(a, b, 2001); f = pdf(g) * g; P.append(np.sum((f[1:] + f[:-1]) / 2 * np.diff(np.log(g))))
    P = np.array(P); P /= P.sum(); h = np.histogram(k, ed)[0]; inside = h.sum(); e = h / inside; d = (P / e - 1) * 100; s = 100 / np.sqrt(np.maximum(h, 1)); z = d / s; mean = lambda p: np.sum(p * (ed[1:] + ed[:-1]) / 2)
    w = (ed[:-1] >= .499) & (ed[1:] <= 1.001); extra = " | 0.5-1 MeV %+.2f(%.2f)%%" % (100 * (P[w].sum() / e[w].sum() - 1), 100 / h[w].sum() ** .5) if w.any() else ""
    _, env, top = chi(t, E, 1.); print("%-10s E %6g cut %.5f n %d below cut %d: chi2 %.0f/%d, largest bin shift with >10,000 photons %+.2f%% , mean k %+.3f%%, envelope/maximum %.4f%s" % (n, E, cut, len(k), (k < cut * .99999).sum(), np.sum(z ** 2), len(h) - 1, d[h > 10000][np.argmax(np.abs(d[h > 10000]))], 100 * (mean(P) / mean(e) - 1), env / top, extra))
for Z, t in tab.items(): print("br%d sha256 %s, %d energies %g to %g MeV, %d photon fractions" % (Z, t[3], len(t[0]), np.exp(t[0][0]), np.exp(t[0][-1]), len(t[1])))
