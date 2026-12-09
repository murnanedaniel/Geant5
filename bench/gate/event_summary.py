#!/usr/bin/env python3
"""Per-event summary of the physics gate quantities for one run (docs/benchmarks/physics_gate.md).

    event_summary.py <run dir> --run <id> -o summary.parquet

<run dir> holds the per-run tables of the chain (one row per event, list columns): tracker_simhits, tracker_hits,
particles, tracks, truth_tracks, calo_cells, calo_clusters, pfos. A table that is missing is skipped, so the
tool also works after the tracking stage alone. The output has one row per event and only sums and counts, so that bench/gate/physics_gate.py can form means and ratios with their errors. Events are named by
(run, gen_key): gen_key is made from the generator momentum of the first particle (see below).

Residuals: a reconstructed track is matched to the particle named in majority_particle_id, and its five
parameters are compared with those of the particle. phi, theta and q/p are taken at the vertex of the particle.
d0 and z0 are compared for particles made within 1 mm of the beam line, with the perigee of a straight line from
the vertex. Each absolute residual is clipped (CLIP below), so that a few mismatched tracks do not set the mean.
"""
import argparse
import glob
import os

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CLIP = {"d0": 0.5, "z0": 2.0, "phi": 0.01, "theta": 0.01, "qop_rel": 0.5}   # mm, mm, rad, rad, fraction
PROMPT_R = 1.0   # mm


def read(run_dir, table, columns):
    files = sorted(glob.glob(os.path.join(run_dir, table, "*.parquet")))
    if not files:
        return None
    # The tables of one run do not list the events in the same order: sort, so that row k is the same event in all.
    return pa.concat_tables([pq.read_table(f, columns=columns) for f in files]).sort_by("event_id").combine_chunks()


def flat(t, name):
    """Values of a list column and the row index of every value."""
    col = t.column(name).chunk(0)
    off = col.offsets.to_numpy()
    values = col.values.to_numpy(zero_copy_only=False)[off[0]:off[-1]]
    counts = np.diff(off)
    return values, np.repeat(np.arange(len(counts)), counts), counts


def by_code(out, prefix, n, rows, codes, weights=None):
    for c in np.unique(codes):
        m = codes == c
        out["%s_det%d" % (prefix, c)] = np.bincount(rows[m], weights=None if weights is None else weights[m], minlength=n)


def frame(t, cols):
    d = {}
    rows = None
    for c in cols:
        v, rows, _ = flat(t, c)
        d[c] = v
    d["row"] = rows
    return pd.DataFrame(d)


def summarise(run_dir, run):
    tabs = {}
    t = read(run_dir, "tracker_simhits", ["event_id", "dE", "detector"])
    if t is not None:
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        de, rows, counts = flat(t, "dE")
        det, _, _ = flat(t, "detector")
        o["tracker_simhits"] = counts
        o["tracker_simhit_de"] = np.bincount(rows, weights=de, minlength=n)
        by_code(o, "tracker_simhits", n, rows, det)
        tabs["simhits"] = pd.DataFrame(o)
    t = read(run_dir, "tracker_hits", ["event_id", "detector", "n_channels"])
    if t is not None:
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        det, rows, counts = flat(t, "detector")
        ch, _, _ = flat(t, "n_channels")
        o["tracker_hits"] = counts
        o["tracker_hit_channels"] = np.bincount(rows, weights=ch, minlength=n)
        by_code(o, "tracker_hits", n, rows, det)
        tabs["hits"] = pd.DataFrame(o)
    for name in ("tracks", "truth_tracks"):
        t = read(run_dir, name, ["event_id", "d0", "z0", "phi", "theta", "qop", "majority_particle_id", "hit_ids"])
        if t is None:
            continue
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        _, rows, counts = flat(t, "d0")
        o[name] = counts
        hits = t.column("hit_ids").chunk(0)
        inner = np.diff(hits.values.offsets.to_numpy()[hits.offsets.to_numpy()[0]:hits.offsets.to_numpy()[-1] + 1])
        o[name + "_hits"] = np.bincount(rows, weights=inner, minlength=n)
        if name == "tracks":
            p = read(run_dir, "particles", ["event_id", "particle_id", "charge", "px", "py", "pz", "vx", "vy", "vz"])
            if p is not None and np.array_equal(p.column("event_id").to_numpy(), o["event_id"]):
                tr = frame(t, ["d0", "z0", "phi", "theta", "qop", "majority_particle_id"])
                pp = frame(p, ["particle_id", "charge", "px", "py", "pz", "vx", "vy", "vz"])
                pp = pp.drop_duplicates(["row", "particle_id"])
                m = tr.merge(pp, left_on=["row", "majority_particle_id"], right_on=["row", "particle_id"], how="inner")
                m = m[m.charge != 0]
                pt = np.hypot(m.px, m.py)
                mom = np.hypot(pt, m.pz)
                tphi = np.arctan2(m.py, m.px)
                # Perigee of the particle from its vertex and direction, as a straight line. Used only for
                # particles made within PROMPT_R of the beam line, where the bending over that distance is small.
                prompt = (np.hypot(m.vx, m.vy) < PROMPT_R).to_numpy()
                res = {
                    "d0": m.d0 - (-m.vx * np.sin(tphi) + m.vy * np.cos(tphi)),
                    "z0": m.z0 - (m.vz - (m.vx * np.cos(tphi) + m.vy * np.sin(tphi)) * m.pz / pt),
                    "phi": np.angle(np.exp(1j * (m.phi - tphi))),
                    "theta": m.theta - np.arctan2(pt, m.pz),
                    "qop_rel": m.qop * mom / m.charge - 1.0,
                }
                r = m.row.to_numpy()
                o["tracks_matched"] = np.bincount(r, minlength=n)
                o["tracks_matched_prompt"] = np.bincount(r[prompt], minlength=n)
                for k, v in res.items():
                    v = np.nan_to_num(np.asarray(v, dtype=float), nan=CLIP[k], posinf=CLIP[k], neginf=-CLIP[k])
                    sel = prompt if k in ("d0", "z0") else np.ones(len(v), bool)
                    o["res_abs_" + k] = np.bincount(r[sel], weights=np.minimum(np.abs(v[sel]), CLIP[k]), minlength=n)
                    o["res_sum_" + k] = np.bincount(r[sel], weights=np.clip(v[sel], -CLIP[k], CLIP[k]), minlength=n)
        tabs[name] = pd.DataFrame(o)
    t = read(run_dir, "particles", ["event_id", "px", "py"])
    if t is not None:
        # event_id is the position of the event in the simulation output, and with threads that order changes
        # from run to run. The momentum of the first particle is copied from the generator record, so its bits
        # name the generator event whatever the order and the seed.
        px, _, counts = flat(t, "px")
        py, _, _ = flat(t, "py")
        first = np.concatenate([[0], np.cumsum(counts)[:-1]])
        key = (px[first].astype(np.float32).view(np.uint32).astype(np.uint64) << np.uint64(32)) \
            | py[first].astype(np.float32).view(np.uint32).astype(np.uint64)
        tabs["particles"] = pd.DataFrame({"event_id": t.column("event_id").to_numpy(), "gen_key": key, "particles": counts})
    t = read(run_dir, "calo_cells", ["event_id", "detector", "energy"])
    if t is not None:
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        e, rows, counts = flat(t, "energy")
        det, _, _ = flat(t, "detector")
        o["calo_cells"] = counts
        o["calo_energy"] = np.bincount(rows, weights=e, minlength=n)
        by_code(o, "calo_energy", n, rows, det, e)
        by_code(o, "calo_cells", n, rows, det)
        tabs["cells"] = pd.DataFrame(o)
    t = read(run_dir, "calo_clusters", ["event_id", "energy"])
    if t is not None:
        e, rows, counts = flat(t, "energy")
        tabs["clusters"] = pd.DataFrame({"event_id": t.column("event_id").to_numpy(), "calo_clusters": counts,
                                         "calo_cluster_energy": np.bincount(rows, weights=e, minlength=t.num_rows)})
    t = read(run_dir, "pfos", ["event_id", "energy", "charge", "pdg"])
    if t is not None:
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        e, rows, counts = flat(t, "energy")
        q, _, _ = flat(t, "charge")
        pdg, _, _ = flat(t, "pdg")
        o["pfos"] = counts
        o["pfo_energy"] = np.bincount(rows, weights=e, minlength=n)
        for label, m in (("charged", q != 0), ("photon", pdg == 22), ("neutral_hadron", (q == 0) & (pdg != 22))):
            o["pfos_" + label] = np.bincount(rows[m], minlength=n)
            o["pfo_energy_" + label] = np.bincount(rows[m], weights=e[m], minlength=n)
        tabs["pfos"] = pd.DataFrame(o)
    if not tabs:
        raise SystemExit("no tables in %s" % run_dir)
    out = None
    for df in tabs.values():
        out = df if out is None else out.merge(df, on="event_id", how="outer")
    out.insert(0, "run", run)
    return out.sort_values("event_id").reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    df = summarise(a.run_dir, a.run)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    df.to_parquet(a.out, index=False)
    print("%s: %d events, %d columns" % (a.out, len(df), df.shape[1]))


if __name__ == "__main__":
    main()
