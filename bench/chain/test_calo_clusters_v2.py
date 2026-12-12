#!/usr/bin/env python3
"""Tests of calo_clusters_v2.py: exact round trips and refusals.   (in the pinned image)

    python3 bench/chain/test_calo_clusters_v2.py      ends with 1 if a test fails
"""
import os
import sys
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calo_clusters_v2 as v2   # noqa: E402
import compact_copy as cc       # noqa: E402

r = np.random.default_rng(7)
D = tempfile.mkdtemp()
F32, U64 = pa.float32(), pa.uint64()


def via_parquet(t):
    b = pa.BufferOutputStream()
    pq.write_table(t, b)
    return pq.read_table(pa.BufferReader(b.getvalue()))


def tables(nev=10, missing=True):
    cells, clusters = [], []
    for e in range(nev):
        n = int(r.integers(0, 60))
        ids = np.unique(r.integers(0, 2 ** 62, n + 5, dtype=np.int64))[:n].astype(np.uint64) * np.uint64(2)
        n = len(ids)
        if n > 3:
            ids[3] = ids[1]                                   # a repeated cell id: the first one is used
        if n:
            ids[0] = np.uint64(2 ** 64 - 1)
        cells.append(ids)
        cl = []
        for _ in range(int(r.integers(0, 6)) if n else 0):
            ref = list(r.choice(ids, int(r.integers(0, 8))))
            if missing and r.random() < 0.3:
                ref.append(np.uint64(12345))                  # not a cell of the event: kept in cell_ids_fix
            cl.append([int(x) for x in ref])
        clusters.append(cl)
    ev = pa.array(np.arange(nev, dtype=np.uint32))
    c = via_parquet(pa.table({"event_id": ev, "cell_id": pa.array(cells, type=pa.list_(U64))}))
    k = [len(x) for x in clusters]
    t = pa.table({"event_id": ev, "cluster_id": pa.array([list(range(x)) for x in k], type=pa.list_(pa.uint32())),
                  "energy": pa.array([r.random(x).astype(np.float32) for x in k], type=pa.list_(F32)),
                  "x": pa.array([r.random(x).astype(np.float32) for x in k], type=pa.list_(F32)),
                  "y": pa.array([r.random(x).astype(np.float32) for x in k], type=pa.list_(F32)),
                  "z": pa.array([r.random(x).astype(np.float32) for x in k], type=pa.list_(F32)),
                  "cell_ids": pa.array(clusters, type=pa.list_(pa.list_(U64)))}).replace_schema_metadata({"table": "reco/calo_clusters"})
    return via_parquet(t), c


def same(t, u):
    return t.schema.equals(u.schema, check_metadata=True) and all(cc.ipc(t[c]) == cc.ipc(u[c]) for c in t.schema.names)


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


t, c = tables()
s = v2.to_v2(t, c)
pc, ps = os.path.join(D, "cells.parquet"), os.path.join(D, "clusters.parquet")
pq.write_table(c, pc)
pq.write_table(s, ps, compression="zstd")
nfix = len(s["cell_ids_fix"].combine_chunks().flatten())
check("round trip through files", same(t, v2.read_calo_clusters(ps, pc)), "%d ids in cell_ids_fix" % nfix)
check("some ids kept in cell_ids_fix", nfix > 0)
idx = s["cell_index"].combine_chunks().flatten().flatten().to_numpy()
check("repeated cell id: index 3 (a repeat of cell 1) never used", not np.any(idx == 3) and np.any(idx == 1))
t0, c0 = tables(missing=False)
check("round trip, every id a cell of its event", same(t0, v2.from_v2(v2.to_v2(t0, c0), c0))
      and len(v2.to_v2(t0, c0)["cell_ids_fix"].combine_chunks().flatten()) == 0)
check("round trip: no events", same(t.slice(0, 0), v2.from_v2(v2.to_v2(t.slice(0, 0), c.slice(0, 0)), c.slice(0, 0))))
cs = c.set_column(1, "cell_id", pa.array([list(x) + [1] for x in c["cell_id"].to_pylist()], type=pa.list_(U64)))
check("reader refuses: other calo_cells", raises(lambda: v2.from_v2(s, cs)))
check("writer refuses: calo_cells of other events", raises(lambda: v2.to_v2(t, c.slice(1))))
ci = s["cell_index"].to_pylist()
e = next(k for k, x in enumerate(ci) if any(len(y) for y in x))
j = next(k for k, y in enumerate(ci[e]) if len(y))
bad = [[list(y) for y in x] for x in ci]; bad[e][j][0] = 10 ** 6
check("reader refuses: an index beyond the cells of its event",
      raises(lambda: v2.from_v2(s.set_column(s.schema.get_field_index("cell_index"), "cell_index", pa.array(bad, type=pa.list_(pa.list_(pa.int32())))), c)))
bad = [[list(y) for y in x] for x in ci]
bad[e][j][0] = -1
check("reader refuses: an index removed without a fix value",
      raises(lambda: v2.from_v2(s.set_column(s.schema.get_field_index("cell_index"), "cell_index", pa.array(bad, type=pa.list_(pa.list_(pa.int32())))), c)))
check("reader refuses: an extra metadata key", raises(lambda: v2.from_v2(s.replace_schema_metadata({**s.schema.metadata, b"x": b"1"}), c)))
fm = s.schema.set(s.schema.get_field_index("cell_index"), s.schema.field("cell_index").with_metadata({"a": "b"}))
check("reader refuses: field metadata on a stored column", raises(lambda: v2.from_v2(s.cast(fm), c)))
check("reader refuses: hash metadata not ASCII", raises(lambda: v2.from_v2(s.replace_schema_metadata({**s.schema.metadata, v2.KEY_CELLS: b"\xff"}), c)))
check("writer refuses: a column missing", raises(lambda: v2.to_v2(t.drop_columns(["z"]), c)))
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
