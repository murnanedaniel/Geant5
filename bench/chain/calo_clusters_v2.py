#!/usr/bin/env python3
"""reco/calo_clusters with cell indices instead of 64-bit cell ids, and the reader that restores the published table.

The cell_ids of a cluster are cells of calo_cells in the same event. The file keeps, for each of them, the index of the
first cell of that event in calo_cells with the same cell id (cell_index, list<list<int32>>), or -1 with the id then kept
in cell_ids_fix (one list per event, in order). The reader needs the cell_id and event_id columns of the calo_cells file
of the same events (published, or stored by calo_cells_v2.py, which keeps both unchanged). The file metadata holds the
SHA-256 of those two columns (g5.calo_clusters.cells_sha256), and the reader refuses calo_cells with another hash.
All other columns are stored unchanged; the published Arrow schema is kept in the file metadata (g5.calo_clusters.schema),
with the same checks as calo_cells_v2.py.

    read_calo_clusters(path, calo_cells_path)
"""
import base64
import hashlib
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from calo_cells_v2 import (MAX_SCHEMA, Unsupported, _check_nullable, _encode_schema, _list, _no_repeated_keys,  # noqa: E402
                           _offsets, _same_type, _validate, _values)
import calo_cells_v2 as _cv2  # noqa: E402

KEY = b"g5.calo_clusters.schema"
KEY_CELLS = b"g5.calo_clusters.cells_sha256"
F32, U64 = pa.float32(), pa.uint64()
L = pa.list_
PUBLISHED = (("event_id", pa.uint32()), ("cluster_id", L(pa.uint32())), ("energy", L(F32)), ("x", L(F32)), ("y", L(F32)),
             ("z", L(F32)), ("cell_ids", L(L(U64))))
STORED_SCHEMA = PUBLISHED[:-1] + (("cell_index", L(L(pa.int32()))), ("cell_ids_fix", L(U64)))
CELLS = (("event_id", pa.uint32()), ("cell_id", L(U64)))


def plain_fields(schema):
    """Refuse stored fields with field metadata or declared not nullable, at every list level (the writers make neither)."""
    for fl0 in schema:
        fl = fl0
        while True:
            if fl.metadata is not None or not fl.nullable:
                raise Unsupported("stored field %s has field metadata or is declared not nullable" % fl0.name)
            if not pa.types.is_list(fl.type):
                break
            fl = fl.type.value_field


def check_schema(schema):
    """Refuse every schema other than the published reco/calo_clusters schema (names, order, types, no field metadata)."""
    names = list(schema.names)
    if len(set(names)) != len(names) or names != [n for n, _ in PUBLISHED]:
        raise Unsupported("columns %s, expected %s" % (names, [n for n, _ in PUBLISHED]))
    for i, (n, typ) in enumerate(PUBLISHED):
        fl = schema.field(i)
        if not _same_type(fl.type, typ):
            raise Unsupported("%s is %s, expected %s" % (n, fl.type, typ))
        while True:
            if fl.metadata is not None:
                raise Unsupported("%s has field metadata %s" % (n, fl.metadata))
            if not pa.types.is_list(fl.type):
                break
            fl = fl.type.value_field


def cells_of(t):
    """(event_id, cell offsets, flat cell ids, sha256) of a calo_cells table with event_id uint32 and cell_id list<uint64>."""
    for n, typ in CELLS:
        if n not in t.schema.names or not _same_type(t.schema.field(n).type, typ):
            raise Unsupported("calo_cells: %s missing or not %s" % (n, typ))
    c = pa.table([t["event_id"].cast(CELLS[0][1]), t["cell_id"].cast(CELLS[1][1])], names=[n for n, _ in CELLS])
    _validate(c)
    if c["event_id"].null_count:
        raise Unsupported("calo_cells: null event ids")
    cells = _list(c["cell_id"])
    sink = pa.BufferOutputStream()
    opts = pa.ipc.IpcWriteOptions(metadata_version=pa.ipc.MetadataVersion.V5, use_legacy_format=False)
    with pa.ipc.new_stream(sink, c.schema, options=opts) as w:
        w.write_table(c.combine_chunks())
    sha = hashlib.sha256(sink.getvalue().to_pybytes()).hexdigest()
    return c["event_id"].to_numpy(), _offsets(cells), _values(cells).to_numpy(), sha


def _encode(co, cid, ro, rid):
    """Per reference: the index of the first cell of its event with that id, or -1."""
    ne = len(co) - 1
    ce = np.repeat(np.arange(ne), np.diff(co)).astype(np.uint64)
    re_ = np.repeat(np.arange(ne), np.diff(ro)).astype(np.uint64)
    keys = np.concatenate([np.column_stack([ce, cid]), np.column_stack([re_, rid])]) if len(cid) + len(rid) else np.zeros((0, 2), np.uint64)
    if len(keys):
        u, inv = np.unique(keys, axis=0, return_inverse=True)
        inv = inv.reshape(-1)
    else:
        u, inv = keys, np.zeros(0, np.int64)
    big = np.iinfo(np.int64).max
    best = np.full(len(u), big, np.int64)
    np.minimum.at(best, inv[:len(cid)], np.arange(len(cid)))
    g = best[inv[len(cid):]]
    found = g != big
    return np.where(found, g - co[:-1][re_.astype(np.int64)] if len(rid) else g, -1)


def to_v2(t, cells):
    """Published calo_clusters table and the calo_cells table of the same events -> stored table."""
    check_schema(t.schema)
    _validate(t)
    for f, c in zip(t.schema, t.columns):
        _check_nullable(f, c)
    ev_c, co, cid, sha = cells_of(cells)
    if t["event_id"].null_count or not np.array_equal(t["event_id"].to_numpy(), ev_c):
        raise Unsupported("calo_cells and calo_clusters do not hold the same events in the same order")
    clo = _offsets(_list(t["cluster_id"]))
    for n, _ in PUBLISHED[2:]:
        if not np.array_equal(_offsets(_list(t[n])), clo):
            raise Unsupported("%s not parallel to cluster_id" % n)
    inner = _list(_values(_list(t["cell_ids"])))
    io = _offsets(inner)
    rid = _values(inner).to_numpy()
    ro = io[clo]                                                    # per-event offsets into the flat references
    if len(rid) >= 2 ** 31 or len(cid) >= 2 ** 31:
        raise Unsupported("more than 2^31 cells or references in a file")
    idx = _encode(co, cid, ro, rid)
    miss = np.where(idx < 0)[0]
    fo = np.searchsorted(miss, ro).astype(np.int32)
    enc = _encode_schema(t.schema)
    if _encode_schema(pa.ipc.open_stream(pa.BufferReader(enc)).schema) != enc:
        raise Unsupported("published schema does not survive an IPC round trip unchanged")
    meta = {KEY: base64.b64encode(enc), KEY_CELLS: sha.encode()}
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("published schema with metadata above %d bytes once encoded" % MAX_SCHEMA)
    cell_index = pa.ListArray.from_arrays(pa.array(clo.astype(np.int32)),
                                          pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), pa.array(idx.astype(np.int32))),
                                          type=L(L(pa.int32())))
    fix = pa.ListArray.from_arrays(pa.array(fo), pa.array(rid[miss], type=U64), type=L(U64))
    cols = [t[n] for n, _ in PUBLISHED[:-1]] + [cell_index, fix]
    stored = pa.schema([pa.field(n, typ) for n, typ in STORED_SCHEMA], metadata=meta)
    return pa.Table.from_arrays([c.cast(typ) for c, (_, typ) in zip(cols, STORED_SCHEMA)], schema=stored)


def from_v2(s, cells):
    """Stored table and the calo_cells table it was written with -> published calo_clusters table."""
    meta = s.schema.metadata or {}
    _no_repeated_keys(s.schema)
    if set(meta) != {KEY, KEY_CELLS}:
        raise Unsupported("file metadata keys %s, expected %s" % (sorted(meta), [KEY, KEY_CELLS]))
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("encoded published schema above %d bytes" % MAX_SCHEMA)
    _validate(s)
    sch = _cv2._schema({_cv2.KEY: meta[KEY]})
    check_schema(sch)
    if s.schema.names != [n for n, _ in STORED_SCHEMA] or not all(_same_type(s.schema.field(n).type, typ) for n, typ in STORED_SCHEMA):
        raise Unsupported("stored columns are not those of this layout: %s" % s.schema)
    plain_fields(s.schema)
    ev_c, co, cid, sha = cells_of(cells)
    if meta[KEY_CELLS] != sha.encode("ascii"):
        raise Unsupported("the file was written with other calo_cells (sha256 %r)" % meta[KEY_CELLS][:80])
    if s["event_id"].null_count or not np.array_equal(s["event_id"].to_numpy(), ev_c):
        raise Unsupported("calo_cells and calo_clusters do not hold the same events in the same order")
    clo = _offsets(_list(s["cluster_id"]))
    for n, _ in STORED_SCHEMA[2:-1]:
        if not np.array_equal(_offsets(_list(s[n])), clo):
            raise Unsupported("%s not parallel to cluster_id" % n)
    inner = _list(_values(_list(s["cell_index"])))
    io = _offsets(inner)
    idx = _values(inner).to_numpy().astype(np.int64)
    ro = io[clo]
    ne = len(clo) - 1
    rev = np.repeat(np.arange(ne), np.diff(ro))
    ncell = np.diff(co)
    if np.any(idx < -1) or np.any(idx >= ncell[rev]):
        raise Unsupported("cell index beyond the calo_cells of its event")
    miss = idx < 0
    fx = _list(s["cell_ids_fix"])
    if not np.array_equal(np.diff(_offsets(fx)), np.bincount(rev[miss], minlength=ne) if ne else np.zeros(0, np.int64)):
        raise Unsupported("cell_ids_fix does not match the references without an index")
    rid = np.zeros(len(idx), np.uint64)
    rid[~miss] = cid[co[:-1][rev[~miss]] + idx[~miss]]
    rid[miss] = _values(fx).to_numpy()
    if not np.array_equal(_encode(co, cid, ro, rid), idx):
        raise Unsupported("cell_index is not the writer's form for the decoded cell ids")
    ft = sch.field("cell_ids").type
    cell_ids = pa.ListArray.from_arrays(pa.array(clo.astype(np.int32)),
                                        pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), pa.array(rid, type=ft.value_type.value_type),
                                                                 type=ft.value_type), type=ft)
    cols = [s[f.name].cast(f.type) for f in sch if f.name != "cell_ids"] + [cell_ids]
    res = pa.Table.from_arrays(cols, schema=sch)
    for f, c in zip(sch, res.columns):
        _check_nullable(f, c)
    return res


def read_calo_clusters(path, calo_cells_path, columns=None):
    """Read one stored calo_clusters file with the calo_cells file of the same events (published or stored)."""
    for p in (path, calo_cells_path):
        if not os.path.isfile(p):
            raise Unsupported("read_calo_clusters reads one file each: %s" % p)
    pf = pq.ParquetFile(path)
    t = pf.read()
    footer = pf.metadata.metadata or {}
    _no_repeated_keys(pf.schema_arrow)
    if pf.schema_arrow.metadata != t.schema.metadata or set(footer) - {b"ARROW:schema", KEY, KEY_CELLS} \
            or any(footer.get(k) != (t.schema.metadata or {}).get(k) for k in (KEY, KEY_CELLS)):
        raise Unsupported("the file footer metadata and its stored Arrow schema disagree")
    cells = pq.ParquetFile(calo_cells_path).read(columns=["event_id", "cell_id"])
    t = from_v2(t, cells)
    return t if columns is None else t.select(columns)
