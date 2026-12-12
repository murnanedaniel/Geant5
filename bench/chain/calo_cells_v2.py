#!/usr/bin/env python3
"""calo_cells without stored positions and with flat contribution lists, and the reader that restores the published table.

Writer (to_v2) and reader (read_calo_cells) need only pyarrow and numpy. The position table is made once per geometry with
DD4hep (positions_from_dd4hep, in the pinned image).

Published columns -> stored columns
  x, y, z                list<float>       -> pos_dbits_x/y/z  list<int32>: float32 bit pattern of the published value minus that of
                                              the position table entry for the cell id (zero for nearly all cells)
  contrib_particle_ids   list<list<uint64>> -> contrib_count list<uint16> per cell, and contrib_id_gaps list<uint32> per event:
                                              the first id of each cell, then the gaps to the next (ids rise strictly in a cell)
  contrib_energies       list<list<float>>  -> contrib_energy list<float> per event, in the same order
  all other columns unchanged. The published Arrow schema, with its metadata, is kept in the file metadata (g5.calo_cells.schema).
Position table: Parquet with cell_id (uint64, sorted, unique) and x, y, z (float32, mm): float32 of the DD4hep cell position.

    calo_cells_v2.py positions <compact xml> <calo_cells files...> -o positions.parquet [--stats stats.json]
"""
import base64
import hashlib
import json
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

KEY = b"g5.calo_cells.schema"
KEY_POS = b"g5.calo_cells.positions_sha256"
POS = ("x", "y", "z")
U64, F32 = pa.uint64(), pa.float32()
# The published calo_cells schema: exactly these columns, in this order, with these types (32-bit list offsets).
# Every type here has an exact Parquet representation.
PUBLISHED = (("event_id", pa.uint32()), ("detector", pa.list_(pa.uint8())), ("cell_id", pa.list_(U64)), ("energy", pa.list_(F32)),
             ("x", pa.list_(F32)), ("y", pa.list_(F32)), ("z", pa.list_(F32)), ("time", pa.list_(F32)),
             ("contrib_particle_ids", pa.list_(pa.list_(U64))), ("contrib_energies", pa.list_(pa.list_(F32))))
REQUIRED = dict(PUBLISHED)
MAX_SCHEMA = 1 << 20      # encoded published schema in the file metadata; far below the Parquet reader's 100 MB footer string limit
STORED_SCHEMA = (("event_id", pa.uint32()), ("detector", pa.list_(pa.uint8())), ("cell_id", pa.list_(U64)), ("energy", pa.list_(F32)),
                 ("pos_dbits_x", pa.list_(pa.int32())), ("pos_dbits_y", pa.list_(pa.int32())), ("pos_dbits_z", pa.list_(pa.int32())),
                 ("time", pa.list_(F32)), ("contrib_count", pa.list_(pa.uint16())), ("contrib_id_gaps", pa.list_(pa.uint32())),
                 ("contrib_energy", pa.list_(F32)))


class Unsupported(Exception):
    """The table cannot be stored in this layout (nulls, ids above 32 bits, ids not rising in a cell, more than 65535 contributions)."""


def _list(col):
    try:
        a = col.combine_chunks() if isinstance(col, pa.ChunkedArray) else col
    except (pa.ArrowInvalid, pa.ArrowCapacityError, OverflowError) as e:
        raise Unsupported("column too large for one list array: %s" % e)
    if not pa.types.is_list(a.type):
        raise Unsupported("%s is not a list with 32-bit offsets" % a.type)
    if a.null_count:
        raise Unsupported("null lists")
    return a


def _ordered(bits):
    """float32 bit patterns -> integers in the order of the values, with -0 and +0 equal. Meaningful for finite values;
    _steps handles the others."""
    i = bits.view(np.int32).astype(np.int64)
    return np.where(i < 0, -(i & 0x7FFFFFFF), i)


def _steps(a, b, cap=1000):
    """Distance in float32 steps between bit patterns a and b, capped at cap: 0 for identical bits, cap when either value is
    NaN or infinite and the bits differ."""
    d = np.minimum(np.abs(_ordered(a) - _ordered(b)), cap)
    finite = np.isfinite(a.view(np.float32)) & np.isfinite(b.view(np.float32))
    return np.where(a == b, 0, np.where(finite, d, cap))


def _validate(t):
    """Full Arrow validation (offsets rising and in range, among others); arrays built by hand can skip it."""
    try:
        t.validate(full=True)
    except (pa.ArrowInvalid, pa.ArrowException) as e:
        raise Unsupported("table fails full Arrow validation: %s" % e)


def check_schema_cells(schema):
    if "cell_id" not in schema.names or not _same_type(schema.field("cell_id").type, REQUIRED["cell_id"]):
        raise Unsupported("cell_id is not list<uint64>")


def check_schema(schema):
    """Refuse every schema other than the published calo_cells schema (column names, order and types; field names inside
    lists and nullability flags may differ and are restored from the stored schema). Nulls in event_id, detector, energy
    and time are stored unchanged; nulls in the transformed columns are refused later."""
    names = list(schema.names)
    if len(set(names)) != len(names):
        raise Unsupported("duplicate column names")
    if names != [n for n, _ in PUBLISHED]:
        raise Unsupported("columns %s, expected %s" % (names, [n for n, _ in PUBLISHED]))
    for i, (n, typ) in enumerate(PUBLISHED):
        if not _same_type(schema.field(i).type, typ):
            raise Unsupported("%s is %s, expected %s" % (n, schema.field(i).type, typ))
        fl = schema.field(i)
        while True:                      # field metadata (such as Arrow extension types) is refused at every list level
            if fl.metadata is not None:      # an empty mapping too: Arrow IPC would return it as None
                raise Unsupported("%s has field metadata %s" % (n, fl.metadata))
            if not pa.types.is_list(fl.type):
                break
            fl = fl.type.value_field


def _same_type(a, b):
    """Same list nesting (list with 32-bit offsets only) and the same leaf type; field names and nullability are kept by
    the reader from the stored schema."""
    while pa.types.is_list(b):
        if not pa.types.is_list(a):
            return False
        a, b = a.value_type, b.value_type
    return not (pa.types.is_list(a) or pa.types.is_large_list(a) or pa.types.is_fixed_size_list(a)) and a.equals(b)


def _offsets(a):
    o = np.asarray(a.offsets, dtype=np.int64)
    return o - o[0]


def _values(a):
    v = a.flatten()
    if v.null_count:
        raise Unsupported("null values")
    return v


_TOKEN = object()


class Positions:
    """A validated position table: pos[0] ids (uint64), pos[1] xyz (float32, shape 3 x n), pos[2] sha256. Made only by
    load_positions or Positions.make. The arrays are views of immutable bytes, so numpy cannot make them writable, and the
    hash stays the hash of the data. Each access makes new array views, so changing the shape or strides of one does not
    change the table."""
    __slots__ = ("_ids", "_xyz", "_n", "_sha")

    def __init__(self, token, ids_bytes, xyz_bytes, n):
        if token is not _TOKEN:
            raise Unsupported("positions must come from load_positions or Positions.make")
        for k, v in (("_ids", ids_bytes), ("_xyz", xyz_bytes), ("_n", n), ("_sha", hashlib.sha256(ids_bytes + xyz_bytes).hexdigest())):
            object.__setattr__(self, k, v)

    def __setattr__(self, k, v):
        raise AttributeError("Positions is read-only")

    def __getitem__(self, i):
        return (lambda: np.frombuffer(self._ids, dtype=np.uint64), lambda: np.frombuffer(self._xyz, dtype=np.float32).reshape(3, self._n),
                lambda: self._sha)[i]()

    @classmethod
    def make(cls, ids, xyz):
        """ids: plain numpy integer array (unsigned, or signed without negative values); xyz: plain numpy float32 array of shape (3, len(ids)).
        Other types are refused rather than converted."""
        if type(ids) is not np.ndarray or type(xyz) is not np.ndarray or xyz.dtype == object:
            raise Unsupported("position table: ids and positions must be plain numpy arrays (no masked arrays or nested lists)")
        if ids.dtype.kind not in "ui" or (ids.dtype.kind == "i" and len(ids) and ids.min() < 0):
            raise Unsupported("position table: ids of type %s" % ids.dtype)
        if xyz.dtype != np.float32:
            raise Unsupported("position table: positions of type %s, expected float32" % xyz.dtype)
        if ids.ndim != 1 or xyz.shape != (3, len(ids)):
            raise Unsupported("position table: shapes %s and %s" % (ids.shape, xyz.shape))
        if len(ids) == 0:
            raise Unsupported("position table is empty")
        ids = ids.astype(np.uint64)
        if np.any(ids[1:] <= ids[:-1]):
            raise Unsupported("position table ids not sorted and unique")
        return cls(_TOKEN, ids.tobytes(), np.ascontiguousarray(xyz).tobytes(), len(ids))


def _positions(pos):
    if not isinstance(pos, Positions):
        raise Unsupported("positions must come from load_positions or Positions.make")
    return pos


def load_positions(path):
    """Positions of a table file: cell_id uint64 sorted and unique, x, y, z float32, no nulls."""
    p = pq.read_table(path)
    for n, typ in (("cell_id", U64), ("x", F32), ("y", F32), ("z", F32)):
        if n not in p.schema.names or not p.schema.field(n).type.equals(typ) or p[n].null_count:
            raise Unsupported("position table: %s missing, of another type or with nulls" % n)
    return Positions.make(p["cell_id"].to_numpy(), np.stack([p[k].to_numpy() for k in POS]))


def _lookup(pos, cid):
    pos = _positions(pos)
    ids, xyz = pos[0], pos[1]
    i = np.searchsorted(ids, cid)
    i[i >= len(ids)] = 0
    if not np.array_equal(ids[i], cid):
        raise Unsupported("%d cell ids are not in the position table" % int(np.sum(ids[i] != cid)))
    return xyz[:, i]


def to_v2(t, pos):
    """Published calo_cells table -> stored table. Refuses (Unsupported) what it cannot store exactly."""
    check_schema(t.schema)
    _validate(t)
    for f, c in zip(t.schema, t.columns):     # nulls where the published schema forbids them would not read back
        _check_nullable(f, c)
    pos = _positions(pos)
    cells = _list(t["cell_id"])
    co = _offsets(cells)
    cid = _values(cells).to_numpy()
    ref = _lookup(pos, cid).view(np.uint32)
    for n in ("detector", "energy", "time"):
        if not np.array_equal(_offsets(_list(t[n])), co):
            raise Unsupported("%s not parallel to cell_id" % n)
    cols, names = [], []
    lt = lambda typ: pa.list_(pa.field("element", typ, nullable=True))
    for n in t.schema.names:
        if n in POS:
            a = _list(t[n])
            if not np.array_equal(_offsets(a), co):
                raise Unsupported("%s not parallel to cell_id" % n)
            got = _values(a).to_numpy().view(np.uint32)
            d = (got - ref[POS.index(n)]).view(np.int32)          # modulo 2^32, exact both ways
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), pa.array(d), type=lt(pa.int32())))
            names.append("pos_dbits_" + n)
        elif n == "contrib_particle_ids":
            a = _list(t[n])
            if not np.array_equal(_offsets(a), co):
                raise Unsupported("contributions not parallel to cell_id")
            inner = _list(_values(a))
            io = _offsets(inner)
            ids = _values(inner).to_numpy()
            cnt = np.diff(io)
            if len(cnt) and cnt.max() > 65535:
                raise Unsupported("more than 65535 contributions in a cell")
            if len(ids) and ids.max() >= 2 ** 32:
                raise Unsupported("particle id above 32 bits")
            g = ids.astype(np.int64)
            gaps = np.empty_like(g)
            if len(g):
                gaps[0] = g[0]
                gaps[1:] = np.diff(g)
                starts = io[:-1][cnt > 0]
                gaps[starts] = g[starts]
                inside = np.ones(len(g), bool)
                inside[starts] = False
                if np.any(gaps[inside] <= 0):
                    raise Unsupported("ids do not rise strictly within a cell")
            eo = io[co]                                            # per-event offsets into the flat contributions
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), pa.array(cnt.astype(np.uint16)), type=lt(pa.uint16())))
            names.append("contrib_count")
            cols.append(pa.ListArray.from_arrays(pa.array(eo.astype(np.int32)), pa.array(gaps.astype(np.uint32)), type=lt(pa.uint32())))
            names.append("contrib_id_gaps")
        elif n == "contrib_energies":
            a = _list(t[n])
            inner = _list(_values(a))
            ref_io = _offsets(_list(_values(_list(t["contrib_particle_ids"]))))
            if not (np.array_equal(_offsets(a), co) and np.array_equal(_offsets(inner), ref_io)):
                raise Unsupported("energies not parallel to the ids")
            v = _values(inner)
            cols.append(pa.ListArray.from_arrays(pa.array(ref_io[co].astype(np.int32)), v, type=lt(v.type)))
            names.append("contrib_energy")
        else:
            cols.append(t[n])
            names.append(n)
    if len(co) and co[-1] >= 2 ** 31 or len(cid) and len(_values(_list(_values(_list(t["contrib_particle_ids"]))))) >= 2 ** 31:
        raise Unsupported("more than 2^31 cells or contributions in a file")
    enc = _encode_schema(t.schema)
    try:
        again = _encode_schema(pa.ipc.open_stream(pa.BufferReader(enc)).schema)
    except (pa.ArrowException, OSError, ValueError) as e:
        raise Unsupported("published schema does not decode from its IPC stream: %s" % e)
    if again != enc:                                  # such as a non-native byte order, which decoding changes
        raise Unsupported("published schema does not survive an IPC round trip unchanged")
    meta = {KEY: base64.b64encode(enc), KEY_POS: pos[2].encode()}
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("published schema with metadata above %d bytes once encoded" % MAX_SCHEMA)
    # every column is cast to the stored type with plain list fields, so no field metadata of the input arrays reaches the file
    stored = pa.schema([pa.field(n, typ) for n, typ in STORED_SCHEMA], metadata=meta)
    return pa.Table.from_arrays([c.cast(typ) for c, (_, typ) in zip(cols, STORED_SCHEMA)], schema=stored)


def _no_repeated_keys(schema):
    """pyarrow's dict of schema metadata keeps only the first value of a repeated key; refuse such schemas."""
    meta = schema.metadata
    if meta and schema.serialize() != schema.with_metadata(meta).serialize():
        raise Unsupported("repeated keys in the file metadata")


def _b64(b):
    try:
        return base64.b64decode(b, validate=True)
    except ValueError as e:              # binascii.Error is a ValueError
        raise Unsupported("encoded published schema is not valid base64: %s" % e)


def _schema(meta):
    raw = _b64(meta[KEY])
    if base64.b64encode(raw) != meta[KEY]:          # excess padding and other non-canonical encodings
        raise Unsupported("encoded published schema is not canonical base64")
    try:
        sch = pa.ipc.open_stream(pa.BufferReader(raw)).schema
    except (pa.ArrowException, OSError, ValueError) as e:
        raise Unsupported("encoded published schema does not decode: %s" % e)
    if _encode_schema(sch) != raw:                 # the whole entry must be the stream the writer makes for this schema
        raise Unsupported("encoded published schema is not the writer's encoding of the schema it holds")
    return sch


def _encode_schema(schema):
    sink = pa.BufferOutputStream()
    # options pinned, so that ARROW_PRE_0_15_IPC_FORMAT and similar settings do not change the bytes
    opts = pa.ipc.IpcWriteOptions(metadata_version=pa.ipc.MetadataVersion.V5, use_legacy_format=False)
    with pa.ipc.new_stream(sink, schema, options=opts):
        pass
    return sink.getvalue().to_pybytes()


def from_v2(s, pos):
    """Stored table -> published calo_cells table, with the published schema and metadata."""
    pos = _positions(pos)
    meta = s.schema.metadata or {}
    _no_repeated_keys(s.schema)
    if set(meta) - {KEY, KEY_POS}:
        raise Unsupported("file metadata keys other than those the writer sets: %s" % sorted(set(meta) - {KEY, KEY_POS}))
    if KEY not in meta or KEY_POS not in meta:
        raise Unsupported("not a stored calo_cells file")
    if meta[KEY_POS].decode() != pos[2]:
        raise Unsupported("the file was written with another position table (sha256 %s)" % meta[KEY_POS].decode())
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("encoded published schema above %d bytes" % MAX_SCHEMA)
    _validate(s)
    sch = _schema(meta)
    check_schema(sch)
    if s.schema.names != [n for n, _ in STORED_SCHEMA] or not all(_same_type(s.schema.field(n).type, typ) for n, typ in STORED_SCHEMA):
        raise Unsupported("stored columns are not those of this layout: %s" % s.schema)
    cells = _list(s["cell_id"])
    co = _offsets(cells)
    cid = _values(cells).to_numpy()
    ref = _lookup(pos, cid).view(np.uint32)
    # every per-cell column must have the cells of each event, and every per-contribution column the contributions of each event
    for n in ("detector", "energy", "time", "pos_dbits_x", "pos_dbits_y", "pos_dbits_z", "contrib_count"):
        if not np.array_equal(_offsets(_list(s[n])), co):
            raise Unsupported("%s not parallel to cell_id" % n)
    cnt = np.asarray(_values(_list(s["contrib_count"])), dtype=np.int64)
    io = np.concatenate([[0], np.cumsum(cnt)])
    for n in ("contrib_id_gaps", "contrib_energy"):
        if not np.array_equal(_offsets(_list(s[n])), io[co]):
            raise Unsupported("%s does not hold the contributions of each event" % n)
    gaps = np.asarray(_values(_list(s["contrib_id_gaps"])), dtype=np.int64)
    c = np.cumsum(gaps)
    starts = io[:-1]
    nz = cnt > 0
    base = np.zeros(len(cnt), np.int64)
    base[nz] = c[starts[nz]] - gaps[starts[nz]]
    ids = c - np.repeat(base, cnt)
    inside = np.ones(len(gaps), bool)
    inside[starts[nz]] = False
    if np.any(gaps[inside] == 0):
        raise Unsupported("stored ids do not rise strictly within a cell")
    if len(ids) and ids.max() >= 2 ** 32:
        raise Unsupported("stored particle id above 32 bits")
    cols = []
    for f in sch:
        n = f.name
        if n in POS:
            d = np.asarray(_values(_list(s["pos_dbits_" + n])), dtype=np.int32).view(np.uint32)
            v = (ref[POS.index(n)] + d).view(np.float32)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), pa.array(v, type=f.type.value_type), type=f.type))
        elif n == "contrib_particle_ids":
            inner = pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), pa.array(ids.astype(np.uint64), type=f.type.value_type.value_type),
                                             type=f.type.value_type)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), inner, type=f.type))
        elif n == "contrib_energies":
            v = _values(_list(s["contrib_energy"]))
            inner = pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), v, type=f.type.value_type)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), inner, type=f.type))
        else:
            cols.append(s[n].cast(f.type))       # same leaf type (checked above); restores list field names and nullability
    out = pa.Table.from_arrays(cols, schema=sch)
    for f, c in zip(sch, out.columns):
        _check_nullable(f, c)
    return out


def _check_nullable(f, c):
    """Refuse nulls where the published schema declares a field not nullable, at every list level."""
    for chunk in (c.chunks if isinstance(c, pa.ChunkedArray) else [c]):
        a, fl = chunk, f
        while True:
            if not fl.nullable and a.null_count:
                raise Unsupported("nulls in %s, which the published schema declares not nullable" % f.name)
            if not pa.types.is_list(fl.type):
                break
            a, fl = a.flatten(), fl.type.value_field


def read_calo_cells(path, positions, columns=None):
    """Read one stored calo_cells file and return the published table (all columns, or those in `columns`). Directories and
    datasets are refused, so that each file is checked against the position table it was written with."""
    pos = positions if isinstance(positions, Positions) else load_positions(positions)
    if not os.path.isfile(path):
        raise Unsupported("read_calo_cells reads one file: %s" % path)
    pf = pq.ParquetFile(path)
    t = pf.read()
    footer = pf.metadata.metadata or {}
    _no_repeated_keys(pf.schema_arrow)
    # the table's schema metadata, the Arrow schema stored in the footer and the footer's own entries must agree
    if pf.schema_arrow.metadata != t.schema.metadata or set(footer) - {b"ARROW:schema", KEY, KEY_POS} \
            or any(footer.get(k) != (t.schema.metadata or {}).get(k) for k in (KEY, KEY_POS)):
        raise Unsupported("the file footer metadata and its stored Arrow schema disagree")
    t = from_v2(t, pos)
    return t if columns is None else t.select(columns)


def positions_from_dd4hep(compact, cell_ids):
    """float32 positions in mm of the given cell ids, from DD4hep's CellIDPositionConverter (needs the pinned image)."""
    import ROOT
    from dd4hep import Detector
    ROOT.gSystem.Load("libDDRec")
    d = Detector.getInstance()
    d.fromXML(compact)
    conv = ROOT.dd4hep.rec.CellIDPositionConverter(d)
    out = np.empty((3, len(cell_ids)), np.float64)
    for i, c in enumerate(cell_ids):
        p = conv.position(int(c))
        out[0, i], out[1, i], out[2, i] = p.x(), p.y(), p.z()
    return (out * 10.0).astype(np.float32)                     # DD4hep cm -> mm


def main():
    import argparse
    import time
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["positions"])
    ap.add_argument("compact")
    ap.add_argument("files", nargs="+")
    ap.add_argument("-o", required=True)
    ap.add_argument("--stats")
    a = ap.parse_args()
    ids = []
    for f in a.files:
        t = pq.read_table(f, columns=["cell_id"])
        check_schema_cells(t.schema)
        ids.append(_values(_list(t["cell_id"])).to_numpy())
    allid = np.concatenate(ids)
    u = np.unique(allid)
    t0 = time.time()
    xyz = positions_from_dd4hep(a.compact, u)
    dt = time.time() - t0
    pq.write_table(pa.table({"cell_id": pa.array(u), "x": xyz[0], "y": xyz[1], "z": xyz[2]}), a.o, compression="zstd", compression_level=9)
    stats = dict(cells=int(len(allid)), unique_cells=int(len(u)), dd4hep_s=dt, table_bytes=__import__("os").path.getsize(a.o), detectors={})
    pos = Positions.make(u, xyz)
    ulp = {}
    for f in a.files:
        t = pq.read_table(f, columns=["cell_id", "detector", "x", "y", "z"])
        cid = _values(_list(t["cell_id"])).to_numpy()
        dd = np.asarray(_values(_list(t["detector"])))
        ref = _lookup(pos, cid).view(np.uint32)
        same = np.ones(len(cid), bool)
        for k, n in enumerate(POS):
            got = _values(_list(t[n])).to_numpy().view(np.uint32)
            same &= got == ref[k]
            for v, c in zip(*np.unique(_steps(got, ref[k]), return_counts=True)):
                ulp[int(v)] = ulp.get(int(v), 0) + int(c)
        for d in np.unique(dd):
            s = stats["detectors"].setdefault(str(int(d)), dict(cells=0, identical=0))
            s["cells"] += int(np.sum(dd == d))
            s["identical"] += int(np.sum(same[dd == d]))
    stats["ulp_differences_per_coordinate"] = {str(k): v for k, v in sorted(ulp.items())}   # 1000: 1000 or more, or NaN or inf
    if a.stats:
        json.dump(stats, open(a.stats, "w"), indent=1)
    tot = sum(s["identical"] for s in stats["detectors"].values()) / max(1, sum(s["cells"] for s in stats["detectors"].values()))
    print("positions: %d cells, %d unique, DD4hep %.0f s, table %.1f MB; bit-identical %.5f; per detector %s"
          % (len(allid), len(u), dt, stats["table_bytes"] / 1e6, tot,
             {d: round(s["identical"] / s["cells"], 5) for d, s in sorted(stats["detectors"].items())}))


if __name__ == "__main__":
    sys.exit(main())
