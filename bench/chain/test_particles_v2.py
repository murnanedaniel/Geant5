#!/usr/bin/env python3
"""Tests of particles_v2.py: exact round trips, with and without corrections, and refusals.   (in the pinned image)

    python3 bench/chain/test_particles_v2.py      ends with 1 if a test fails
"""
import base64
import os
import sys
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import particles_v2 as v2       # noqa: E402
import compact_copy as cc       # noqa: E402

r = np.random.default_rng(5)
D = tempfile.mkdtemp()
F32, I64, U64 = pa.float32(), pa.int64(), pa.uint64()


def event(n, perturb):
    pid = np.sort(r.choice(10 ** 6, n, replace=False)).astype(np.uint64)
    mass = r.choice([0.0, 0.000511, 0.13957, 0.938], n).astype(np.float32)
    p = r.normal(0, 5, (3, n)).astype(np.float32)
    energy = np.sqrt(p[0].astype(np.float64) ** 2 + p[1].astype(np.float64) ** 2 + p[2].astype(np.float64) ** 2
                     + mass.astype(np.float64) ** 2).astype(np.float32)
    parents = []
    for j in range(n):
        k = int(r.integers(0, 3)) if j else 0
        cand = list(pid[:j].astype(np.int64)) + [-5, 10 ** 7]           # ids not in the event are allowed
        parents.append([int(x) for x in r.choice(cand, k)] if k and cand else [])
    daughters = [[] for _ in range(n)]
    idx = {int(x): i for i, x in enumerate(pid)}
    for j in range(n):
        for q in parents[j]:
            if q in idx:
                daughters[idx[q]].append(int(pid[j]))
    parent_id = [q[0] if q else -1 for q in parents]
    if perturb and n > 3:
        energy[1] = np.nextafter(energy[1], np.float32(1e9))
        energy[2] = np.nan
        parent_id[3] = 77
        daughters[0] = list(reversed(daughters[0])) + [123]
        daughters[2] = []
    return pid, mass, energy, p, parent_id, parents, daughters


def table(nev=12, perturb=True, sizes=None):
    evs = [event(int(s), perturb) for s in (sizes if sizes is not None else r.integers(0, 30, nev))]
    cols = {"event_id": pa.array(np.arange(len(evs), dtype=np.uint32))}
    def per(name, fn, typ):
        cols[name] = pa.array([fn(e) for e in evs], type=pa.list_(typ))
    per("particle_id", lambda e: e[0], U64)
    per("pdg_id", lambda e: np.full(len(e[0]), 211, np.int64), I64)
    per("mass", lambda e: e[1], F32)
    per("energy", lambda e: e[2], F32)
    for n in ("charge", "vx", "vy", "vz", "time"):
        per(n, lambda e: r.normal(0, 1, len(e[0])).astype(np.float32), F32)
    per("px", lambda e: e[3][0], F32)
    per("py", lambda e: e[3][1], F32)
    per("pz", lambda e: e[3][2], F32)
    per("perigee_d0", lambda e: np.full(len(e[0]), np.nan, np.float32), F32)
    per("perigee_z0", lambda e: np.zeros(len(e[0]), np.float32), F32)
    per("vertex_primary", lambda e: np.ones(len(e[0]), np.uint16), pa.uint16())
    per("parent_id", lambda e: np.array(e[4], np.int64), I64)
    per("primary", lambda e: np.zeros(len(e[0]), bool), pa.bool_())
    for n in ("generator_status", "simulator_status", "color_a", "color_b"):
        per(n, lambda e: np.zeros(len(e[0]), np.int32), pa.int32())
    per("parent_ids", lambda e: e[5], pa.list_(I64))
    per("daughter_ids", lambda e: e[6], pa.list_(I64))
    for n in ("endpoint_x", "endpoint_y", "endpoint_z", "endpoint_px", "endpoint_py", "endpoint_pz"):
        per(n, lambda e: r.normal(0, 1, len(e[0])).astype(np.float32), F32)
    t = pa.table(cols).replace_schema_metadata({"schema_version": "x", "table": "truth/particles"})
    b = pa.BufferOutputStream()
    pq.write_table(t, b)
    return pq.read_table(pa.BufferReader(b.getvalue()))


def same(t, u):
    return t.schema.equals(u.schema, check_metadata=True) and all(cc.ipc(t[c]) == cc.ipc(u[c]) for c in t.schema.names)


def roundtrip(t):
    s = v2.to_v2(t)
    p = os.path.join(D, "s.parquet")
    if os.path.exists(p):
        os.remove(p)
    pq.write_table(s, p, compression="zstd")
    return v2.read_particles(p), s


def raises(fn):
    try:
        fn()
    except v2.Unsupported:
        return True
    return False


fails = []


def check(name, ok, info=""):
    print("%-66s %s %s" % (name, "ok" if ok else "FAILED", info))
    if not ok:
        fails.append(name)


t = table(perturb=False)
u, s = roundtrip(t)
check("round trip, no corrections", same(t, u), "fixes %s" % [len(s[n + "_fix_at"].combine_chunks().flatten()) for n in v2.DERIVED])
check("no corrections needed when the columns follow the rules", all(len(s[n + "_fix_at"].combine_chunks().flatten()) == 0 for n in v2.DERIVED))
t = table(perturb=True)
u, s = roundtrip(t)
nfix = [len(s[n + "_fix_at"].combine_chunks().flatten()) for n in v2.DERIVED]
check("round trip with corrections (bit-level energy, NaN, parent_id, daughters)", same(t, u), "fixes %s" % nfix)
check("corrections stored for every perturbed event", min(nfix) > 0)
check("round trip: no events", same(t.slice(0, 0), roundtrip(t.slice(0, 0))[0]))
te = table(sizes=[0, 0, 5, 0])
check("round trip: events without particles", same(te, roundtrip(te)[0]))
check("reader: columns=['energy']", v2.read_particles(os.path.join(D, "s.parquet"), columns=["energy"]).schema.names == ["energy"])
check("stored columns: no energy, parent_id or daughter_ids", not set(v2.DERIVED) & set(s.schema.names))

# writer refusals
n = t.num_rows
def swap(tab, name, arr):
    return tab.set_column(tab.schema.get_field_index(name), name, arr)
check("refused: a column missing", raises(lambda: v2.to_v2(t.drop_columns(["color_a"]))))
check("refused: energy as float64", raises(lambda: v2.to_v2(swap(t, "energy", t["energy"].cast(pa.list_(pa.float64()))))))
tn = swap(t, "px", pa.array([[None] * len(x) if len(x) else [] for x in t["px"].to_pylist()], type=pa.list_(F32)))
check("refused: null px", raises(lambda: v2.to_v2(tn)))
tp = swap(t, "pdg_id", pa.array([[1] * (len(x) + 1) for x in t["pdg_id"].to_pylist()], type=pa.list_(I64)))
check("refused: a column not parallel to particle_id", raises(lambda: v2.to_v2(tp)))
check("refused: field metadata", raises(lambda: v2.to_v2(t.set_column(0, t.schema.field(0).with_metadata({b"a": b"b"}), t[0]))))

# reader refusals on edited stored tables
def edit(name, value, typ):
    return s.set_column(s.schema.get_field_index(name), name, pa.array(value, type=pa.list_(typ)))
ev_sizes = [len(x) for x in t["particle_id"].to_pylist()]
big = int(np.argmax(ev_sizes))
at = s["parent_id_fix_at"].to_pylist()
fx = s["parent_id_fix"].to_pylist()
bad_at = [list(a) for a in at]; bad_at[big] = bad_at[big] + [ev_sizes[big] + 3]; bad_fx = [list(a) for a in fx]; bad_fx[big] = bad_fx[big] + [1]
beyond = edit("parent_id_fix_at", bad_at, pa.uint32())
beyond = beyond.set_column(s.schema.get_field_index("parent_id_fix"), "parent_id_fix", pa.array(bad_fx, type=pa.list_(I64)))
check("reader refuses: a correction beyond the particles of its event", raises(lambda: v2.from_v2(beyond)))
check("reader refuses: corrections and indices of different lengths", raises(lambda: v2.from_v2(edit("parent_id_fix", bad_fx, I64))))
two_at = [list(a) for a in at]; two_fx = [list(a) for a in fx]
two_at[big] = [3, 3]; two_fx[big] = [77, 78]
st = edit("parent_id_fix_at", two_at, pa.uint32())
st = st.set_column(st.schema.get_field_index("parent_id_fix"), "parent_id_fix", pa.array(two_fx, type=pa.list_(I64)))
check("reader refuses: correction indices not rising", raises(lambda: v2.from_v2(st)))
comp = v2._derive(t, v2._offsets(v2._list(t["particle_id"])))[1]
po = v2._offsets(v2._list(t["particle_id"]))
eq_fx = [list(a) for a in fx]
eq_fx[big] = [int(comp[po[big] + j]) for j in at[big]]
check("reader refuses: a correction equal to the computed value", raises(lambda: v2.from_v2(edit("parent_id_fix", eq_fx, I64))))
check("reader refuses: an extra metadata key", raises(lambda: v2.from_v2(s.replace_schema_metadata({**s.schema.metadata, b"x": b"1"}))))
check("reader refuses: a calo_cells schema key", raises(lambda: v2.from_v2(s.replace_schema_metadata({b"g5.calo_cells.schema": s.schema.metadata[v2.KEY]}))))
raw = base64.b64decode(s.schema.metadata[v2.KEY])
check("reader refuses: a changed schema stream", raises(lambda: v2.from_v2(s.replace_schema_metadata({v2.KEY: base64.b64encode(raw[:-8] + b"\xff" * 8)}))))
check("reader refuses: a stored column dropped", raises(lambda: v2.from_v2(s.drop_columns(["vx"]))))
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
