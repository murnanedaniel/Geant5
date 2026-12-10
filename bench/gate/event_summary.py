#!/usr/bin/env python3
"""Per-event summary of the physics gate quantities for one run (docs/benchmarks/physics_gate.md).

    event_summary.py <run dir> --run <id> --hepmc <generator file> --expect-events N -o summary.parquet

<run dir> holds the per-run tables of the chain (one row per event, list columns): tracker_simhits, tracker_hits,
particles, tracks, truth_tracks, calo_cells, calo_clusters, pfos. A table that is missing is skipped, so the
tool also works after the tracking stage alone. The output has one row per event and only sums and counts, so that
bench/gate/physics_gate.py can form means and ratios with their errors.

Naming an event. event_id is the position of the event in the simulation output, and with threads that order
changes from run to run. With --hepmc every event is traced back to its position in the generator file
(gen_event, from 0): the particles of the truth record are looked up, by PDG code and momentum, among the
particles of every generator event. One generator event must hold at least three of them and at least twice as
many as any other, and no generator event may be used twice, or the tool stops. An event with fewer than three
particles stops the tool as well. The summary also carries gen_file, the first 16 hex digits of the SHA-256 of
the generator file. An event is named by (run, gen_file, gen_event): the run number is given by the caller, and
gen_file ties the position to the file that was read, so two files under one run number never pair.
Without --hepmc there are no such columns and the summary cannot be used in a paired test.

Residuals: a reconstructed track is matched to the particle named in majority_particle_id, and its five
parameters are compared with those of the particle. phi, theta and q/p are taken at the vertex of the particle.
d0 and z0 are compared for particles made within 1 mm of the beam line, with the perigee of a straight line from
the vertex. Each absolute residual is clipped (CLIP below), so that a few mismatched tracks do not set the mean.
"""
import argparse
import glob
import gzip
import hashlib
import json
import os

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

CLIP = {"d0": 0.5, "z0": 2.0, "phi": 0.01, "theta": 0.01, "qop_rel": 0.5}   # mm, mm, rad, rad, fraction
PROMPT_R = 1.0   # mm


READS = ("tracker_simhits", "tracker_hits", "tracks", "truth_tracks", "particles", "calo_cells", "calo_clusters", "pfos")


def table_hashes(run_dir):
    """SHA-256 of every file of the tables that summarise() reads, by its path in the run directory."""
    out = {}
    for f in sorted(f for t in READS for f in glob.glob(os.path.join(run_dir, t, "*.parquet"))):
        h = hashlib.sha256()
        with open(f, "rb") as x:
            for block in iter(lambda: x.read(1 << 24), b""):
                h.update(block)
        out[os.path.relpath(f, run_dir)] = h.hexdigest()
    return out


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


TRACKER_CODES = range(0, 9)
CALO_CODES = range(9, 15)


def by_code(out, prefix, n, rows, codes, weights=None, known=TRACKER_CODES):
    """One column per detector code of the known list, so that every run has the same columns."""
    extra = set(np.unique(codes).tolist()) - set(known)
    if extra:
        raise SystemExit("%s: detector codes %s are not in the list %s" % (prefix, sorted(extra), list(known)))
    for c in known:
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


def clipped(v, clip, what):
    """Absolute and signed residuals, clipped. A residual that is not finite is invalid input: a missing track
    parameter must not turn into a number."""
    bad = ~np.isfinite(v)
    if bad.any():
        raise SystemExit("%s: %d matched tracks have no finite value" % (what, int(bad.sum())))
    return np.minimum(np.abs(v), clip), np.clip(v, -clip, clip)


def f32(x):
    return float(np.float32(x))


def file_id(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()[:16]


def gen_ordinals(t, hepmc, need=3):
    """Position in the generator file of every event of the particles table t (sorted by event_id)."""
    op = gzip.open if hepmc.endswith(".gz") else open
    where = {}   # (pdg, px, py, pz as float32 bits) -> generator events that hold such a particle
    n = -1
    v2 = False
    with op(hepmc, "rt") as f:
        for line in f:
            c = line[0]
            if c == "P":
                p = line.split()
                k = (int(p[2]), f32(p[3]), f32(p[4]), f32(p[5])) if v2 else (int(p[3]), f32(p[4]), f32(p[5]), f32(p[6]))
                # one int for a particle seen in one generator event (nearly all), a set otherwise: memory
                o = where.get(k)
                if o is None:
                    where[k] = n
                elif isinstance(o, set):
                    o.add(n)
                elif o != n:
                    where[k] = {o, n}
            elif c == "E" and line[1] == " ":
                n += 1
            elif c == "H" and "IO_GenEvent" in line:
                v2 = True
    cols = {c: t.column(c).chunk(0) for c in ("pdg_id", "px", "py", "pz")}
    off = cols["px"].offsets.to_numpy()
    vals = {c: cols[c].values.to_numpy(zero_copy_only=False) for c in cols}
    out = np.full(t.num_rows, -1, dtype=np.int64)
    margin = []
    for i in range(t.num_rows):
        # Each particle votes for the generator events that hold it. Particles made by Geant4 are in no
        # generator event and do not vote. The winner needs at least `need` votes and twice those of any other.
        votes = {}
        m = off[i + 1] - off[i]
        for j in range(off[i], off[i] + m):
            k = (int(vals["pdg_id"][j]), f32(vals["px"][j]), f32(vals["py"][j]), f32(vals["pz"][j]))
            o = where.get(k, ())
            for e in ((o,) if isinstance(o, int) else o):
                votes[e] = votes.get(e, 0) + 1
        if m == 0:
            raise SystemExit("event at row %d has no particle: it cannot be traced to a generator event" % i)
        rank = sorted(votes.items(), key=lambda kv: -kv[1])
        if not rank or rank[0][1] < need or (len(rank) > 1 and 2 * rank[1][1] > rank[0][1]):
            raise SystemExit("event at row %d is not traced to one generator event of %s: votes %s"
                             % (i, hepmc, rank[:3]))
        out[i] = rank[0][0]
        margin.append((rank[0][1], rank[1][1] if len(rank) > 1 else 0))
    if len(set(out.tolist())) != len(out):
        raise SystemExit("two events were traced to the same generator event of %s" % hepmc)
    print("traced %d events to %s: fewest votes for a winner %d, most votes for a runner-up %d"
          % (len(out), os.path.basename(hepmc), min(a for a, _ in margin), max(b for _, b in margin)))
    return out


def summarise(run_dir, run, hepmc=None):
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
                    sel = prompt if k in ("d0", "z0") else np.ones(len(m), bool)
                    a, sg = clipped(np.asarray(v, dtype=float)[sel], CLIP[k], "%s: residual %s" % (run_dir, k))
                    o["res_abs_" + k] = np.bincount(r[sel], weights=a, minlength=n)
                    o["res_sum_" + k] = np.bincount(r[sel], weights=sg, minlength=n)
        tabs[name] = pd.DataFrame(o)
    t = read(run_dir, "particles", ["event_id", "pdg_id", "px", "py", "pz"])
    if t is not None:
        _, _, counts = flat(t, "px")
        o = {"event_id": t.column("event_id").to_numpy(), "particles": counts}
        if hepmc:
            o["gen_event"] = gen_ordinals(t, hepmc)
            o["gen_file"] = file_id(hepmc)
        tabs["particles"] = pd.DataFrame(o)
    t = read(run_dir, "calo_cells", ["event_id", "detector", "energy"])
    if t is not None:
        n = t.num_rows
        o = {"event_id": t.column("event_id").to_numpy()}
        e, rows, counts = flat(t, "energy")
        det, _, _ = flat(t, "detector")
        o["calo_cells"] = counts
        o["calo_energy"] = np.bincount(rows, weights=e, minlength=n)
        by_code(o, "calo_energy", n, rows, det, e, known=CALO_CODES)
        by_code(o, "calo_cells", n, rows, det, known=CALO_CODES)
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
    for name, df in tabs.items():
        if df.event_id.duplicated().any():
            raise SystemExit("%s: table %s lists an event twice" % (run_dir, name))
        if out is not None and set(df.event_id) != set(out.event_id):
            raise SystemExit("%s: table %s does not hold the same events as the tables before it" % (run_dir, name))
        out = df if out is None else out.merge(df, on="event_id", how="inner")
    if out.isna().any().any():
        raise SystemExit("%s: missing values in %s" % (run_dir, list(out.columns[out.isna().any()])))
    out.insert(0, "run", run)
    return out.sort_values("event_id").reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--hepmc", default=None, help="the generator file of this run (HepMC2 or HepMC3 text)")
    ap.add_argument("--expect-events", type=int, default=None, help="stop unless the run has this many events")
    a = ap.parse_args()
    inputs = table_hashes(a.run_dir)
    df = summarise(a.run_dir, a.run, a.hepmc)
    if a.expect_events is not None and len(df) != a.expect_events:
        raise SystemExit("%s: %d events, expected %d" % (a.run_dir, len(df), a.expect_events))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    tmp = a.out + ".tmp%d" % os.getpid()
    t = pa.Table.from_pandas(df, preserve_index=False)
    # What the summary was made from: bench/gate/check_outputs.py compares it with the tables of the run.
    t = t.replace_schema_metadata({**(t.schema.metadata or {}), b"g5_inputs": json.dumps(inputs).encode()})
    pq.write_table(t, tmp)
    os.replace(tmp, a.out)
    print("%s: %d events, %d columns" % (a.out, len(df), df.shape[1]))


if __name__ == "__main__":
    main()
