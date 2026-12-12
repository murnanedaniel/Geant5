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
import json
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

KEY = b"g5.calo_cells.schema"
POS = ("x", "y", "z")


class Unsupported(Exception):
    """The table cannot be stored in this layout (nulls, ids above 32 bits, ids not rising in a cell, more than 65535 contributions)."""


def _list(col):
    a = col.combine_chunks() if isinstance(col, pa.ChunkedArray) else col
    if a.null_count:
        raise Unsupported("null lists")
    return a


def _offsets(a):
    o = np.asarray(a.offsets, dtype=np.int64)
    return o - o[0]


def _values(a):
    v = a.flatten()
    if v.null_count:
        raise Unsupported("null values")
    return v


def load_positions(path):
    p = pq.read_table(path)
    ids = np.asarray(p["cell_id"], dtype=np.uint64)
    if np.any(np.diff(ids) == 0) or np.any(np.diff(ids.astype(np.float64)) < 0):
        raise ValueError("position table ids not sorted and unique")
    return ids, np.stack([np.asarray(p[k], dtype=np.float32) for k in POS])


def _lookup(pos, cid):
    ids, xyz = pos
    i = np.searchsorted(ids, cid)
    i[i >= len(ids)] = 0
    if not np.array_equal(ids[i], cid):
        raise Unsupported("%d cell ids are not in the position table" % int(np.sum(ids[i] != cid)))
    return xyz[:, i]


def to_v2(t, pos):
    """Published calo_cells table -> stored table."""
    cells = _list(t["cell_id"])
    co = _offsets(cells)
    cid = np.asarray(_values(cells), dtype=np.uint64)
    ref = _lookup(pos, cid).view(np.uint32)
    cols, names = [], []
    lt = lambda typ: pa.list_(pa.field("element", typ, nullable=True))
    for n in t.schema.names:
        if n in POS:
            a = _list(t[n])
            if not np.array_equal(_offsets(a), co):
                raise Unsupported("%s not parallel to cell_id" % n)
            got = np.asarray(_values(a), dtype=np.float32).view(np.uint32)
            d = (got - ref[POS.index(n)]).view(np.int32)          # modulo 2^32, exact both ways
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), pa.array(d), type=lt(pa.int32())))
            names.append("pos_dbits_" + n)
        elif n == "contrib_particle_ids":
            a = _list(t[n])
            if not np.array_equal(_offsets(a), co):
                raise Unsupported("contributions not parallel to cell_id")
            inner = _list(_values(a))
            io = _offsets(inner)
            ids = np.asarray(_values(inner), dtype=np.uint64)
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
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, t.schema):
        pass
    meta = {KEY: base64.b64encode(sink.getvalue().to_pybytes())}
    return pa.Table.from_arrays(cols, names=names).replace_schema_metadata(meta)


def _schema(meta):
    return pa.ipc.open_stream(pa.BufferReader(base64.b64decode(meta[KEY]))).schema


def from_v2(s, pos):
    """Stored table -> published calo_cells table, with the published schema and metadata."""
    sch = _schema(s.schema.metadata)
    cells = _list(s["cell_id"])
    co = _offsets(cells)
    cid = np.asarray(_values(cells), dtype=np.uint64)
    ref = _lookup(pos, cid).view(np.uint32)
    cols = []
    for f in sch:
        n = f.name
        if n in POS:
            d = np.asarray(_values(_list(s["pos_dbits_" + n])), dtype=np.int32).view(np.uint32)
            v = (ref[POS.index(n)] + d).view(np.float32)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), pa.array(v, type=f.type.value_type), type=f.type))
        elif n == "contrib_particle_ids":
            cnt = np.asarray(_values(_list(s["contrib_count"])), dtype=np.int64)
            gaps = np.asarray(_values(_list(s["contrib_id_gaps"])), dtype=np.int64)
            io = np.concatenate([[0], np.cumsum(cnt)])
            c = np.cumsum(gaps)
            starts = io[:-1]
            base = np.zeros(len(cnt), np.int64)
            nz = cnt > 0
            base[nz] = c[starts[nz]] - gaps[starts[nz]]
            ids = (c - np.repeat(base, cnt)).astype(np.uint64)
            inner = pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), pa.array(ids, type=f.type.value_type.value_type), type=f.type.value_type)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), inner, type=f.type))
            io_ids = io
        elif n == "contrib_energies":
            cnt = np.asarray(_values(_list(s["contrib_count"])), dtype=np.int64)
            io = np.concatenate([[0], np.cumsum(cnt)])
            v = _values(_list(s["contrib_energy"]))
            inner = pa.ListArray.from_arrays(pa.array(io.astype(np.int32)), v, type=f.type.value_type)
            cols.append(pa.ListArray.from_arrays(pa.array(co.astype(np.int32)), inner, type=f.type))
        else:
            cols.append(s[n])
    return pa.Table.from_arrays(cols, schema=sch)


def read_calo_cells(path, positions, columns=None):
    """Read a stored calo_cells file and return the published table (all columns, or those in `columns`)."""
    pos = load_positions(positions) if isinstance(positions, str) else positions
    t = from_v2(pq.read_table(path), pos)
    return t.select(columns) if columns else t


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
    ids, det = [], []
    for f in a.files:
        t = pq.read_table(f, columns=["cell_id", "detector"])
        ids.append(np.asarray(_values(_list(t["cell_id"])), dtype=np.uint64))
        det.append(np.asarray(_values(_list(t["detector"]))))
    allid, alldet = np.concatenate(ids), np.concatenate(det)
    u = np.unique(allid)
    t0 = time.time()
    xyz = positions_from_dd4hep(a.compact, u)
    dt = time.time() - t0
    pq.write_table(pa.table({"cell_id": pa.array(u), "x": xyz[0], "y": xyz[1], "z": xyz[2]}), a.o, compression="zstd", compression_level=9)
    stats = dict(cells=int(len(allid)), unique_cells=int(len(u)), dd4hep_s=dt, table_bytes=__import__("os").path.getsize(a.o), detectors={})
    pos = (u, xyz)
    for f in a.files:
        t = pq.read_table(f, columns=["cell_id", "detector", "x", "y", "z"])
        cid = np.asarray(_values(_list(t["cell_id"])), dtype=np.uint64)
        dd = np.asarray(_values(_list(t["detector"])))
        ref = _lookup(pos, cid).view(np.uint32)
        same = np.ones(len(cid), bool)
        for k, n in enumerate(POS):
            same &= np.asarray(_values(_list(t[n])), dtype=np.float32).view(np.uint32) == ref[k]
        for d in np.unique(dd):
            s = stats["detectors"].setdefault(str(int(d)), dict(cells=0, identical=0))
            s["cells"] += int(np.sum(dd == d))
            s["identical"] += int(np.sum(same[dd == d]))
    if a.stats:
        json.dump(stats, open(a.stats, "w"), indent=1)
    tot = sum(s["identical"] for s in stats["detectors"].values()) / max(1, sum(s["cells"] for s in stats["detectors"].values()))
    print("positions: %d cells, %d unique, DD4hep %.0f s, table %.1f MB; bit-identical %.5f; per detector %s"
          % (len(allid), len(u), dt, stats["table_bytes"] / 1e6, tot,
             {d: round(s["identical"] / s["cells"], 5) for d, s in sorted(stats["detectors"].items())}))


if __name__ == "__main__":
    sys.exit(main())
