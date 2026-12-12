#!/usr/bin/env python3
"""truth/particles without the columns that follow from others, and the reader that restores the published table.

Writer (to_v2) and reader (read_particles) need only pyarrow and numpy. Three published columns are not stored; the reader
computes them from stored columns, then applies the stored corrections, so the published values come back exactly:
  energy        float32(sqrt(px^2 + py^2 + pz^2 + mass^2)), computed in double from the float32 columns
  parent_id     the first entry of parent_ids, or -1 for a particle without parents
  daughter_ids  the particle_id of every particle of the event that names this particle in its parent_ids, in particle
                order (a particle naming it twice appears twice); parent ids that match no particle of the event are skipped
For each of the three the file keeps, per event, the indices of the particles where the computed value differs from the
published one (for energy: differs in its bit pattern) and the published values there:
  <col>_fix_at list<uint32>, <col>_fix list<T> (list<list<int64>> for daughter_ids).
All other columns are stored unchanged. The published Arrow schema, with its metadata, is kept in the file metadata
(g5.particles.schema), with the same checks on writing and reading as calo_cells_v2.py.
"""
import base64
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from calo_cells_v2 import (MAX_SCHEMA, Unsupported, _check_nullable, _encode_schema, _list, _no_repeated_keys,  # noqa: E402
                           _offsets, _same_type, _validate, _values)
import calo_cells_v2 as _cv2  # noqa: E402

KEY = b"g5.particles.schema"
F32, I64, U64 = pa.float32(), pa.int64(), pa.uint64()
L = pa.list_
PUBLISHED = (("event_id", pa.uint32()), ("particle_id", L(U64)), ("pdg_id", L(I64)), ("mass", L(F32)), ("energy", L(F32)),
             ("charge", L(F32)), ("vx", L(F32)), ("vy", L(F32)), ("vz", L(F32)), ("time", L(F32)), ("px", L(F32)), ("py", L(F32)),
             ("pz", L(F32)), ("perigee_d0", L(F32)), ("perigee_z0", L(F32)), ("vertex_primary", L(pa.uint16())), ("parent_id", L(I64)),
             ("primary", L(pa.bool_())), ("generator_status", L(pa.int32())), ("simulator_status", L(pa.int32())),
             ("color_a", L(pa.int32())), ("color_b", L(pa.int32())), ("parent_ids", L(L(I64))), ("daughter_ids", L(L(I64))),
             ("endpoint_x", L(F32)), ("endpoint_y", L(F32)), ("endpoint_z", L(F32)), ("endpoint_px", L(F32)),
             ("endpoint_py", L(F32)), ("endpoint_pz", L(F32)))
DERIVED = ("energy", "parent_id", "daughter_ids")
FIX_TYPE = {"energy": F32, "parent_id": I64, "daughter_ids": L(I64)}
STORED_SCHEMA = tuple((n, t) for n, t in PUBLISHED if n not in DERIVED) + tuple(
    x for n in DERIVED for x in ((n + "_fix_at", L(pa.uint32())), (n + "_fix", L(FIX_TYPE[n]))))
# per-particle columns whose values the computation reads: nulls there are refused
INPUTS = ("particle_id", "mass", "px", "py", "pz", "parent_ids")


def check_schema(schema):
    """Refuse every schema other than the published truth/particles schema (names, order, types, no field metadata)."""
    names = list(schema.names)
    if len(set(names)) != len(names):
        raise Unsupported("duplicate column names")
    if names != [n for n, _ in PUBLISHED]:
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


def _ramp(lengths):
    """0..n-1 for each length, concatenated."""
    lengths = np.asarray(lengths, np.int64)
    if not len(lengths) or lengths.sum() == 0:
        return np.zeros(0, np.int64)
    starts = np.repeat(np.cumsum(lengths) - lengths, lengths)
    return np.arange(lengths.sum(), dtype=np.int64) - starts


def _flat(t, n):
    """Values of a per-particle list column, with nulls refused."""
    return _values(_list(t[n])).to_numpy(zero_copy_only=False)


def _nested(t, n):
    """(per-particle offsets, flat int64 values) of a list<list<int64>> column."""
    inner = _list(_values(_list(t[n])))
    return _offsets(inner), _values(inner).to_numpy()


def _derive(t, po):
    """Computed energy, parent_id and daughter_ids (as offsets and values) for a table with the published input columns."""
    m, px, py, pz = (_flat(t, n).astype(np.float64) for n in ("mass", "px", "py", "pz"))
    energy = np.sqrt(px * px + py * py + pz * pz + m * m).astype(np.float32)
    pio, piv = _nested(t, "parent_ids")
    cnt = np.diff(pio)
    parent_id = np.full(len(cnt), -1, np.int64)
    parent_id[cnt > 0] = piv[pio[:-1][cnt > 0]]
    # daughters: each (child j, parent id p) entry, in particle order of j, goes to the particle of the same event with id p
    pid = _flat(t, "particle_id").astype(np.uint64).view(np.int64)
    n = len(pid)
    ev = np.repeat(np.arange(len(po) - 1), np.diff(po))                 # event index of each particle
    child = np.repeat(np.arange(n), cnt)                                # particle index of each parent entry
    order = np.lexsort((pid, ev))                                       # particles sorted by (event, id), stable
    keys_ev, keys_id = ev[order], pid[order]
    e_entry = ev[child]
    # first particle with (event, id) >= (e_entry, piv), by a search on the event block
    lo = np.searchsorted(keys_ev, e_entry, side="left")
    hi = np.searchsorted(keys_ev, e_entry, side="right")
    pos = lo.copy()
    for_entries = np.arange(len(piv))
    if len(piv):
        # binary search of piv inside [lo, hi) per entry, vectorised over entries
        a, b = lo.copy(), hi.copy()
        while True:
            act = a < b
            if not act.any():
                break
            mid = (a + b) // 2
            go = act & (keys_id[np.minimum(mid, n - 1)] < piv)
            a = np.where(go, mid + 1, a)
            b = np.where(act & ~go, mid, b)
        pos = a
    found = (pos < hi) & (keys_id[np.minimum(pos, max(n - 1, 0))] == piv) if n else np.zeros(len(piv), bool)
    target = np.full(len(piv), -1, np.int64)
    target[found] = order[pos[found]]
    keep = for_entries[found]
    tgt = target[keep]
    srt = np.argsort(tgt, kind="stable")                                # by target particle, entries keep particle order
    d_vals = pid[child[keep][srt]]
    d_cnt = np.bincount(tgt, minlength=n) if n else np.zeros(0, np.int64)
    d_off = np.concatenate([[0], np.cumsum(d_cnt)]).astype(np.int64)
    return energy, parent_id, (d_off, d_vals)


def _differs_lists(a_off, a_val, b_off, b_val):
    """Per element: list a differs from list b."""
    la, lb = np.diff(a_off), np.diff(b_off)
    diff = la != lb
    same_len = np.where(~diff)[0]
    if len(same_len):
        ln = la[same_len]
        r = _ramp(ln)
        ia = np.repeat(a_off[:-1][same_len], ln) + r
        ib = np.repeat(b_off[:-1][same_len], ln) + r
        bad = a_val[ia] != b_val[ib]
        owner = np.repeat(same_len, ln)
        diff[np.unique(owner[bad])] = True
    return diff


def _per_event(idx, po, values, typ):
    """(fix_at list<uint32>, fix list<typ>) per event from global particle indices idx (sorted) and their values."""
    eo = np.searchsorted(idx, po).astype(np.int32)
    ev = np.repeat(np.arange(len(po) - 1), np.diff(eo))
    local = (idx - po[:-1][ev]).astype(np.uint32)
    at = pa.ListArray.from_arrays(pa.array(eo), pa.array(local, type=pa.uint32()), type=L(pa.uint32()))
    fix = pa.ListArray.from_arrays(pa.array(eo), values, type=L(typ))
    return at, fix


def to_v2(t):
    """Published truth/particles table -> stored table. Refuses (Unsupported) what it cannot store exactly."""
    check_schema(t.schema)
    _validate(t)
    for f, c in zip(t.schema, t.columns):
        _check_nullable(f, c)
    part = _list(t["particle_id"])
    po = _offsets(part)
    for n, _ in PUBLISHED[1:]:
        if not np.array_equal(_offsets(_list(t[n])), po):
            raise Unsupported("%s not parallel to particle_id" % n)
    for n in INPUTS + DERIVED:
        if n in ("parent_ids", "daughter_ids"):
            _nested(t, n)
        else:
            _flat(t, n)                                               # refuses nulls
    if len(po) and po[-1] >= 2 ** 31:
        raise Unsupported("more than 2^31 particles in a file")
    energy, parent_id, (d_off, d_val) = _derive(t, po)
    fixes = {}
    e_pub = _flat(t, "energy").astype(np.float32)
    i = np.where(energy.view(np.uint32) != e_pub.view(np.uint32))[0]
    fixes["energy"] = _per_event(i, po, pa.array(e_pub[i], type=F32), F32)
    p_pub = _flat(t, "parent_id").astype(np.int64)
    i = np.where(parent_id != p_pub)[0]
    fixes["parent_id"] = _per_event(i, po, pa.array(p_pub[i], type=I64), I64)
    b_off, b_val = _nested(t, "daughter_ids")
    i = np.where(_differs_lists(d_off, d_val, b_off, b_val))[0]
    inner = _list(_values(_list(t["daughter_ids"])))
    fixes["daughter_ids"] = _per_event(i, po, inner.take(pa.array(i, type=pa.int64())).cast(L(I64)), L(I64))
    enc = _encode_schema(t.schema)
    try:
        again = _encode_schema(pa.ipc.open_stream(pa.BufferReader(enc)).schema)
    except (pa.ArrowException, OSError, ValueError) as e:
        raise Unsupported("published schema does not decode from its IPC stream: %s" % e)
    if again != enc:
        raise Unsupported("published schema does not survive an IPC round trip unchanged")
    meta = {KEY: base64.b64encode(enc)}
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("published schema with metadata above %d bytes once encoded" % MAX_SCHEMA)
    cols = [t[n] for n, _ in PUBLISHED if n not in DERIVED]
    for n in DERIVED:
        cols += list(fixes[n])
    stored = pa.schema([pa.field(n, typ) for n, typ in STORED_SCHEMA], metadata=meta)
    return pa.Table.from_arrays([c.cast(typ) for c, (_, typ) in zip(cols, STORED_SCHEMA)], schema=stored)


def _schema(meta):
    return _cv2._schema({_cv2.KEY: meta[KEY]})


def from_v2(s):
    """Stored table -> published truth/particles table, with the published schema and metadata."""
    meta = s.schema.metadata or {}
    _no_repeated_keys(s.schema)
    if set(meta) != {KEY}:
        raise Unsupported("file metadata keys %s, expected only %s" % (sorted(meta), KEY))
    if len(meta[KEY]) > MAX_SCHEMA:
        raise Unsupported("encoded published schema above %d bytes" % MAX_SCHEMA)
    _validate(s)
    sch = _schema(meta)
    check_schema(sch)
    if s.schema.names != [n for n, _ in STORED_SCHEMA] or not all(_same_type(s.schema.field(n).type, typ) for n, typ in STORED_SCHEMA):
        raise Unsupported("stored columns are not those of this layout: %s" % s.schema)
    po = _offsets(_list(s["particle_id"]))
    ev_n = np.diff(po)
    for n, _ in STORED_SCHEMA[1:]:
        if n.endswith("_fix_at") or n.endswith("_fix"):
            continue
        if not np.array_equal(_offsets(_list(s[n])), po):
            raise Unsupported("%s not parallel to particle_id" % n)
    for n in INPUTS:
        if n == "parent_ids":
            _nested(s, n)
        else:
            _flat(s, n)
    energy, parent_id, (d_off, d_val) = _derive(s, po)
    out = {}
    for n in DERIVED:
        at = _list(s[n + "_fix_at"])
        fx = _list(s[n + "_fix"])
        eo = _offsets(at)
        if not np.array_equal(eo, _offsets(fx)):
            raise Unsupported("%s_fix and %s_fix_at differ in length" % (n, n))
        local = _values(at).to_numpy().astype(np.int64)
        ev = np.repeat(np.arange(len(eo) - 1), np.diff(eo))
        if np.any(local >= ev_n[ev]):
            raise Unsupported("%s_fix_at beyond the particles of its event" % n)
        inside = np.ones(len(local), bool)
        inside[eo[:-1][np.diff(eo) > 0]] = False
        if np.any(np.diff(local, prepend=-1)[inside] <= 0):
            raise Unsupported("%s_fix_at not rising within an event" % n)
        idx = po[:-1][ev] + local
        if n == "energy":
            v = _values(fx).to_numpy()
            if np.any(v.view(np.uint32) == energy[idx].view(np.uint32)):
                raise Unsupported("energy_fix holds a value equal to the computed one")
            e = energy.copy()
            e[idx] = v
            out[n] = e
        elif n == "parent_id":
            v = _values(fx).to_numpy()
            if np.any(v == parent_id[idx]):
                raise Unsupported("parent_id_fix holds a value equal to the computed one")
            p = parent_id.copy()
            p[idx] = v
            out[n] = p
        else:
            inner = _list(_values(fx))
            f_off, f_val = _offsets(inner), _values(inner).to_numpy()
            sub_off = np.concatenate([[0], np.cumsum(np.diff(d_off)[idx])]).astype(np.int64)
            sub_val = d_val[np.repeat(d_off[:-1][idx], np.diff(d_off)[idx]) + _ramp(np.diff(d_off)[idx])]
            if np.any(~_differs_lists(sub_off, sub_val, f_off, f_val)):
                raise Unsupported("daughter_ids_fix holds a list equal to the computed one")
            ln = np.diff(d_off).copy()
            ln[idx] = np.diff(f_off)
            start = d_off[:-1].copy()
            start[idx] = len(d_val) + f_off[:-1]
            allv = np.concatenate([d_val, f_val])
            vals = allv[np.repeat(start, ln) + _ramp(ln)]
            out[n] = (np.concatenate([[0], np.cumsum(ln)]), vals)
    cols = []
    for f in sch:
        n = f.name
        if n in ("energy", "parent_id"):
            cols.append(pa.ListArray.from_arrays(pa.array(po.astype(np.int32)), pa.array(out[n], type=f.type.value_type), type=f.type))
        elif n == "daughter_ids":
            off, vals = out[n]
            inner = pa.ListArray.from_arrays(pa.array(off.astype(np.int32)), pa.array(vals, type=f.type.value_type.value_type),
                                             type=f.type.value_type)
            cols.append(pa.ListArray.from_arrays(pa.array(po.astype(np.int32)), inner, type=f.type))
        else:
            cols.append(s[n].cast(f.type))
    res = pa.Table.from_arrays(cols, schema=sch)
    for f, c in zip(sch, res.columns):
        _check_nullable(f, c)
    return res


def read_particles(path, columns=None):
    """Read one stored truth/particles file and return the published table (all columns, or those in `columns`)."""
    if not os.path.isfile(path):
        raise Unsupported("read_particles reads one file: %s" % path)
    pf = pq.ParquetFile(path)
    t = pf.read()
    footer = pf.metadata.metadata or {}
    _no_repeated_keys(pf.schema_arrow)
    if pf.schema_arrow.metadata != t.schema.metadata or set(footer) - {b"ARROW:schema", KEY} \
            or footer.get(KEY) != (t.schema.metadata or {}).get(KEY):
        raise Unsupported("the file footer metadata and its stored Arrow schema disagree")
    t = from_v2(t)
    return t if columns is None else t.select(columns)
