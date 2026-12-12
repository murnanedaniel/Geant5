#!/usr/bin/env python3
"""Tests of calo_cells_v2.py: exact round trips, and refusal of every input it cannot store exactly.   (in the pinned image)

    python3 bench/chain/test_calo_cells_v2.py      ends with 1 if a test fails
"""
import os
import sys
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calo_cells_v2 as v2      # noqa: E402
import compact_copy as cc       # noqa: E402

F32, U64 = pa.float32(), pa.uint64()
r = np.random.default_rng(3)
D = tempfile.mkdtemp()


def postab(ids, xyz, name="pos.parquet"):
    p = os.path.join(D, name)
    pq.write_table(pa.table({"cell_id": pa.array(ids, type=U64), "x": pa.array(xyz[0], type=F32), "y": pa.array(xyz[1], type=F32),
                             "z": pa.array(xyz[2], type=F32)}), p)
    return p


IDS = np.unique(r.integers(0, 2 ** 63 - 1, 600, dtype=np.int64).astype(np.uint64) * np.uint64(2))[:500]
XYZ = r.normal(0, 1000, (3, 500)).astype(np.float32)
XYZ[0, :5] = 0.0
POS = v2.load_positions(postab(IDS, XYZ))


def published(nev=20, gaps_max=5000):
    ev = []
    for e in range(nev):
        n = int(r.integers(0, 40))
        c = r.choice(IDS, n)
        p = XYZ[:, np.searchsorted(IDS, c)].copy()
        p[1, :2] = np.nextafter(p[1, :2], np.float32(1e9))
        if n:
            p[0, 0] = -0.0
        con = [np.sort(r.choice(gaps_max, int(r.integers(0, 4)), replace=False)).astype(np.uint64) for _ in range(n)]
        en = [r.random(len(x)).astype(np.float32) for x in con]
        if n and len(en[0]):
            en[0][0] = np.nan
        ev.append((c, p, con, en))
    t = pa.table({"event_id": pa.array(np.arange(nev, dtype=np.uint32)),
                  "detector": pa.array([np.full(len(c), 9, np.uint8) for c, *_ in ev]),
                  "cell_id": pa.array([c for c, *_ in ev], type=pa.list_(U64)),
                  "energy": pa.array([r.random(len(c)).astype(np.float32) for c, *_ in ev]),
                  "x": pa.array([p[0] for _, p, *_ in ev], type=pa.list_(F32)), "y": pa.array([p[1] for _, p, *_ in ev], type=pa.list_(F32)),
                  "z": pa.array([p[2] for _, p, *_ in ev], type=pa.list_(F32)),
                  "time": pa.array([r.random(len(c)).astype(np.float32) for c, *_ in ev]),
                  "contrib_particle_ids": pa.array([list(con) for *_, con, _ in ev], type=pa.list_(pa.list_(U64))),
                  "contrib_energies": pa.array([list(en) for *_, en in ev], type=pa.list_(pa.list_(F32)))}
                 ).replace_schema_metadata({"table": "reco/calo_cells", "k": "v"})
    b = pa.BufferOutputStream()
    pq.write_table(t, b)
    return pq.read_table(pa.BufferReader(b.getvalue()))       # as published files are read


def roundtrip(t, pos=POS, level=9):
    s = v2.to_v2(t, pos)
    ch, _, _ = cc.choose(s, level)
    p = os.path.join(D, "stored.parquet")
    pq.write_table(s, p, **cc.options(ch, level)[0])
    return v2.read_calo_cells(p, pos)


def same(t, u):
    return t.schema.equals(u.schema, check_metadata=True) and all(cc.ipc(t[c]) == cc.ipc(u[c]) for c in t.schema.names)


def refused(t, pos=POS):
    try:
        v2.to_v2(t, pos)
    except v2.Unsupported as e:
        return str(e)
    return None


def swap(t, name, arr):
    i = t.schema.get_field_index(name)
    return t.set_column(i, pa.field(name, arr.type), arr)


fails = []


def check(name, ok, info=""):
    print("%-58s %s %s" % (name, "ok" if ok else "FAILED", info))
    if not ok:
        fails.append(name)


t = published()
check("round trip: random events", same(t, roundtrip(t)))
check("round trip: no events", same(t.slice(0, 0), roundtrip(t.slice(0, 0))))
t2 = published(gaps_max=2 ** 32 - 1)
check("round trip: ids up to 2^32-1", same(t2, roundtrip(t2)), "max id %d" % max(max((max(c) for c in ev if len(c)), default=0) for ev in t2["contrib_particle_ids"].to_pylist()))
check("reader returns selected columns", roundtrip(t).select(["x"]).num_columns == 1)
n = t.num_rows
check("refused: float64 positions", refused(swap(t, "x", pa.array([[1 + 2 ** -30]] * n, type=pa.list_(pa.float64())))) is not None)
check("refused: float64 particle ids", refused(swap(t, "contrib_particle_ids", pa.array([[[1.5]]] * n, type=pa.list_(pa.list_(pa.float64()))))) is not None)
check("refused: float64 cell ids", refused(swap(t, "cell_id", pa.array([[float(IDS[0]) + 0.5]] * n, type=pa.list_(pa.float64())))) is not None)
check("refused: large_list positions", refused(swap(t, "x", t["x"].cast(pa.large_list(F32)))) is not None)
check("refused: reserved name present", refused(t.append_column("pos_dbits_x", pa.array([[0]] * n, type=pa.list_(pa.int32())))) is not None)
check("refused: null in a position list", refused(swap(t, "y", pa.array([None] + [[]] * (n - 1), type=pa.list_(F32)))) is not None)
one = lambda ids, en=None: pa.table({"cell_id": pa.array([[IDS[0]]], type=pa.list_(U64)), "x": pa.array([[XYZ[0, 0]]], type=pa.list_(F32)),
                                     "y": pa.array([[XYZ[1, 0]]], type=pa.list_(F32)), "z": pa.array([[XYZ[2, 0]]], type=pa.list_(F32)),
                                     "contrib_particle_ids": pa.array([[ids]], type=pa.list_(pa.list_(U64))),
                                     "contrib_energies": pa.array([[en or [1.0] * len(ids)]], type=pa.list_(pa.list_(F32)))})
check("refused: particle id above 32 bits", refused(one([2 ** 40])) is not None)
check("refused: ids not rising in a cell", refused(one([5, 3])) is not None)
check("refused: equal ids in a cell", refused(one([5, 5])) is not None)
check("refused: energies not parallel to ids", refused(one([5, 6], [1.0])) is not None)
check("refused: cell missing from the position table", refused(t, v2.load_positions(postab(IDS[1:], XYZ[:, 1:], "p2.parquet"))) is not None)
x2 = XYZ.copy(); x2[0, 7] = 2.0
other = v2.load_positions(postab(IDS, x2, "p3.parquet"))
s = v2.to_v2(t, POS); p = os.path.join(D, "s.parquet"); pq.write_table(s, p)
try:
    v2.read_calo_cells(p, other); ok = False
except v2.Unsupported:
    ok = True
check("reader refuses another position table", ok)
for name, ids in (("empty", np.zeros(0, np.uint64)), ("not sorted near 2^53", np.array([2 ** 53 + 1, 2 ** 53], np.uint64)), ("repeated id", np.array([4, 4], np.uint64))):
    try:
        v2.load_positions(postab(ids, np.zeros((3, len(ids)), np.float32), "p4.parquet")); ok = False
    except v2.Unsupported:
        ok = True
    check("position table refused: " + name, ok)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
