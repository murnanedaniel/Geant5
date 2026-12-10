"""Charged particle-flow objects of the stored stock reference (25 ns window): object energy, track momentum, true momentum, cluster energy.
charged.py <out.parquet> <run>...   (stored tables only)"""
import sys, glob, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq, uproot
pa.set_cpu_count(1)
C = os.environ["G5_WINDOW_REF_CHAIN"] + "/runs/"
def rd(u, t, cols): return pq.read_table(glob.glob("%s%d/%s/*.parquet" % (C, u, t))[0], columns=["event_id"] + cols).to_pandas().set_index("event_id")
def one(run):
    u = run - 1000
    P = rd(u, "pfos", ["pdg", "charge", "energy", "cluster_ids", "track_ids"]); T = rd(u, "tracks", ["qop", "theta", "phi", "d0", "z0", "track_id", "majority_particle_id", "hit_ids", "hit_outlier"])
    K = rd(u, "calo_clusters", ["cluster_id", "energy"]); M = rd(u, "particles", ["particle_id", "pdg_id", "px", "py", "pz", "energy", "vx", "vy", "primary"])
    f = uproot.open("%s%d/tracksummary_ambi.root" % (C, u)); s = f[[k for k in f.keys() if "tracksummary" in k][0]]
    names = ["event_nr", "track_nr", "chi2Sum", "NDF", "nMeasurements", "nOutliers", "nHoles", "nSharedHits", "eQOP_fit", "err_eQOP_fit"]
    S = {k: s[k].array(library="np") for k in names}; si = {int(np.ravel(v)[0]): i for i, v in enumerate(S["event_nr"])}
    out = []
    for e in P.index:
        p, t, k, m = P.loc[e], T.loc[e], K.loc[e], M.loc[e]
        cl = dict(zip(k.cluster_id, k.energy)); ti = {i: j for j, i in enumerate(t.track_id)}; mi = {i: j for j, i in enumerate(m.particle_id)}
        for j in np.nonzero(p.charge != 0)[0]:
            ids = list(p.track_ids[j]); ec = sum(cl.get(c, 0.) for c in p.cluster_ids[j])
            if not ids: out.append((run, e, j, p.pdg[j], p.energy[j], 0, ec) + (np.nan,)*20); continue
            a = [ti[i] for i in ids if i in ti]
            if not a: out.append((run, e, j, p.pdg[j], p.energy[j], -len(ids), ec) + (np.nan,)*20); continue
            b = max(a, key=lambda q: abs(1 / t.qop[q])); q = mi.get(t.majority_particle_id[b])
            tr = (np.nan,)*5 if q is None else (m.pdg_id[q], (m.px[q]**2 + m.py[q]**2 + m.pz[q]**2)**.5, (m.px[q]**2 + m.py[q]**2)**.5, (m.vx[q]**2 + m.vy[q]**2)**.5, float(m.primary[q]))
            i = si[e]; w = np.nonzero(np.asarray(S["track_nr"][i]) == t.track_id[b])[0]
            fit = tuple(float(S[n][i][w[0]]) for n in names[2:]) if len(w) else (np.nan,)*8
            out.append((run, e, j, p.pdg[j], p.energy[j], len(ids), ec, abs(1/t.qop[b]), t.theta[b], t.phi[b], t.d0[b], t.z0[b], len(t.hit_ids[b]), int(np.sum(t.hit_outlier[b]))) + tr + fit)
    return pd.DataFrame(out, columns="run event_id pfo pdg e_pfo n_trk e_cluster p_trk theta phi d0 z0 n_hits n_outl true_pdg p_true pt_true vr_true primary chi2 ndf n_meas n_outl_fit n_holes n_shared qop_fit err_qop".split())
if __name__ == "__main__":
    with ProcessPoolExecutor(int(os.environ.get("NP", "1"))) as ex: d = pd.concat(ex.map(one, [int(r) for r in sys.argv[2:]]))
    d.to_parquet(sys.argv[1]); print(len(d))
