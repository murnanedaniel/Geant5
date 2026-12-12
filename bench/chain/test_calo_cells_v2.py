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
IDS[-1] = np.uint64(2 ** 64 - 1)                                  # the largest cell id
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
        if n and gaps_max >= 2 ** 32 - 1:
            con[-1] = np.array([0, 2 ** 32 - 1], np.uint64)      # the smallest and the largest particle id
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
t2 = published(gaps_max=2 ** 32)
check("round trip: ids up to 2^32-1", same(t2, roundtrip(t2)), "max id %d" % max(max((max(c) for c in ev if len(c)), default=0) for ev in t2["contrib_particle_ids"].to_pylist()))
s0 = v2.to_v2(t, POS); p0 = os.path.join(D, "one.parquet"); pq.write_table(s0, p0)
check("reader: columns=['x', 'energy']", v2.read_calo_cells(p0, POS, columns=["x", "energy"]).schema.names == ["x", "energy"])
check("reader: columns=[]", v2.read_calo_cells(p0, POS, columns=[]).num_columns == 0)
check("reader: position table given as a path", same(t, v2.read_calo_cells(p0, os.path.join(D, "pos.parquet"))))
one = lambda ids, en=None: pa.table({"event_id": pa.array([0], type=pa.uint32()), "detector": pa.array([[9]], type=pa.list_(pa.uint8())),
                                     "cell_id": pa.array([[IDS[0]]], type=pa.list_(U64)), "energy": pa.array([[1.0]], type=pa.list_(F32)),
                                     "x": pa.array([[XYZ[0, 0]]], type=pa.list_(F32)),
                                     "y": pa.array([[XYZ[1, 0]]], type=pa.list_(F32)), "z": pa.array([[XYZ[2, 0]]], type=pa.list_(F32)),
                                     "time": pa.array([[1.0]], type=pa.list_(F32)),
                                     "contrib_particle_ids": pa.array([[ids]], type=pa.list_(pa.list_(U64))),
                                     "contrib_energies": pa.array([[en if en is not None else [1.0] * len(ids)]], type=pa.list_(pa.list_(F32)))})
def via_parquet(x):
    b = pa.BufferOutputStream(); pq.write_table(x, b); return pq.read_table(pa.BufferReader(b.getvalue()))


o1 = via_parquet(one([5, 9]))
check("round trip: one cell", same(o1, roundtrip(o1)))
n = t.num_rows
check("refused: float64 positions", refused(swap(t, "x", pa.array([[1 + 2 ** -30]] * n, type=pa.list_(pa.float64())))) is not None)
check("refused: float64 particle ids", refused(swap(t, "contrib_particle_ids", pa.array([[[1.5]]] * n, type=pa.list_(pa.list_(pa.float64()))))) is not None)
check("refused: float64 cell ids", refused(swap(t, "cell_id", pa.array([[float(IDS[0]) + 0.5]] * n, type=pa.list_(pa.float64())))) is not None)
check("refused: large_list positions", refused(swap(t, "x", t["x"].cast(pa.large_list(F32)))) is not None)
check("refused: reserved name present", refused(t.append_column("pos_dbits_x", pa.array([[0]] * n, type=pa.list_(pa.int32())))) is not None)
ms = (2 ** 32) * 86_400_000
check("refused: an extra Date64 column", refused(one([5]).append_column("extra_date", pa.array([ms], type=pa.int64()).view(pa.date64()))) is not None)
check("refused: x twice (Unsupported, not KeyError)", refused(one([5]).append_column("x", one([5])["x"])) is not None)
check("refused: a column missing", refused(one([5]).drop_columns(["time"])) is not None)
check("refused: columns in another order", refused(one([5]).select(["detector", "event_id"] + one([5]).schema.names[2:])) is not None)
check("refused: energy as float64", refused(swap(one([5]), "energy", pa.array([[1.0]], type=pa.list_(pa.float64())))) is not None)
check("refused: more than 65535 contributions", refused(one(list(range(1, 65538)))) is not None)
check("refused: null inside the contribution lists", refused(swap(one([5]), "contrib_particle_ids", pa.array([[None]], type=pa.list_(pa.list_(U64))))) is not None)
check("refused: null particle id", refused(swap(one([5]), "contrib_particle_ids", pa.array([[[None]]], type=pa.list_(pa.list_(U64))))) is not None)
check("refused: a plain tuple as positions", refused(t, (POS[0], POS[1], POS[2])) is not None)
def raises(fn, exc=(v2.Unsupported,)):
    try:
        fn()
    except exc:
        return True
    return False


def write_into(arr):
    arr[0] = arr[0]


check("positions: arrays cannot be written", raises(lambda: write_into(POS[1][0]), (ValueError,)))
check("positions: arrays cannot be made writable", raises(lambda: POS[1].setflags(write=True), (ValueError,)))
check("positions: attributes cannot be replaced", raises(lambda: setattr(POS, "_xyz", XYZ), (AttributeError,)))
check("positions: direct construction refused", raises(lambda: v2.Positions(None, IDS.tobytes(), XYZ.tobytes(), len(IDS))))
check("positions: fractional ids refused", raises(lambda: v2.Positions.make(np.array([1.5, 2.5]), np.zeros((3, 2), np.float32))))
check("positions: negative ids refused", raises(lambda: v2.Positions.make(np.array([-1, 2]), np.zeros((3, 2), np.float32))))
check("positions: masked ids refused", raises(lambda: v2.Positions.make(np.ma.array([7], mask=[True]), np.zeros((3, 1), np.float32))))
mm = np.ma.array([7], dtype=np.float32, mask=True)
check("positions: masked coordinates inside a list refused", raises(lambda: v2.Positions.make(np.array([1], np.uint64), [mm, mm, mm])))
check("positions: float64 xyz refused", raises(lambda: v2.Positions.make(IDS, XYZ.astype(np.float64))))
check("positions: hash as before (ids bytes + xyz bytes)", POS[2] == __import__("hashlib").sha256(IDS.tobytes() + XYZ.tobytes()).hexdigest())
check("refused: null in a position list", refused(swap(t, "y", pa.array([None] + [[]] * (n - 1), type=pa.list_(F32)))) is not None)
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
pa_ = os.path.join(D, "dir"); os.makedirs(pa_, exist_ok=True); pq.write_table(s, os.path.join(pa_, "a.parquet"))
try:
    v2.read_calo_cells(pa_, POS); ok = False
except v2.Unsupported:
    ok = True
check("reader refuses a directory", ok)
bad = s.set_column(s.schema.get_field_index("contrib_count"), "contrib_count", s["contrib_count"].cast(pa.list_(pa.uint32())))
try:
    v2.from_v2(bad, POS); ok = False
except v2.Unsupported:
    ok = True
check("reader refuses a stored column of another type", ok)
# stored files that the writer cannot produce: the reader refuses them
two = via_parquet(pa.concat_tables([one([5]), one([7])]))
s2 = v2.to_v2(two, POS)


def stored_swap(name, value, typ):
    return s2.set_column(s2.schema.get_field_index(name), name, pa.array(value, type=pa.list_(typ)))


s1 = v2.to_v2(one([5, 9]), POS)
for name, gaps in (("repeated id from a zero gap", [[5, 0]]), ("id above 32 bits from the gaps", [[4294967295, 1]])):
    bad = s1.set_column(s1.schema.get_field_index("contrib_id_gaps"), "contrib_id_gaps", pa.array(gaps, type=pa.list_(pa.uint32())))
    check("reader refuses: " + name, raises(lambda: v2.from_v2(bad, POS)))
check("reader refuses: corrections moved to another event", raises(lambda: v2.from_v2(stored_swap("pos_dbits_x", [[0, 1], []], pa.int32()), POS)))
check("reader refuses: no correction for a cell", raises(lambda: v2.from_v2(s1.set_column(s1.schema.get_field_index("pos_dbits_y"), "pos_dbits_y",
                                                                                   pa.array([[]], type=pa.list_(pa.int32()))), POS)))
check("reader refuses: counts moved to another event", raises(lambda: v2.from_v2(stored_swap("contrib_count", [[1, 1], []], pa.uint16()), POS)))
check("reader refuses: gaps moved to another event", raises(lambda: v2.from_v2(stored_swap("contrib_id_gaps", [[5, 7], []], pa.uint32()), POS)))
check("reader refuses: energies moved to another event", raises(lambda: v2.from_v2(stored_swap("contrib_energy", [[], [1.0, 1.0]], F32), POS)))
for n, typ, val in (("energy", F32, [[1.0, 2.0], []]), ("time", F32, [[1.0, 2.0], []]), ("detector", pa.uint8(), [[9, 9], []])):
    check("writer refuses: %s moved to another event" % n, refused(swap(two, n, pa.array(val, type=pa.list_(typ)))) is not None)
    check("reader refuses: %s moved to another event" % n, raises(lambda: v2.from_v2(stored_swap(n, val, typ), POS)))
check("writer refuses: schema metadata above the limit", refused(one([5]).replace_schema_metadata({b"k": b"x" * (1 << 20)})) is not None)
def restride():
    p0 = POS[1]
    p0.strides = (0, 4)
check("positions: changing strides of one view leaves the table", (restride() or True) and POS[1].strides == (4 * len(IDS), 4) and np.array_equal(POS[1], XYZ))
check("round trip: list fields named item, not read through Parquet", same(one([5, 9]), roundtrip(one([5, 9]))))
ext = one([5]); ext = ext.set_column(0, ext.schema.field(0).with_metadata({b"ARROW:extension:name": b"arrow.uuid"}), ext[0])
check("writer refuses: extension metadata on a field", refused(ext) is not None)
inner = one([5]); fi = inner.schema.field("energy")
inner = inner.set_column(3, fi.with_type(pa.list_(fi.type.value_field.with_metadata({b"k": b"v"}))), inner["energy"])
check("writer refuses: metadata on a list element field", refused(inner) is not None)
big = one([5]).replace_schema_metadata({b"k": b"x" * (1 << 20)})
bs = pa.BufferOutputStream()
with pa.ipc.new_stream(bs, big.schema):
    pass
import base64
sbig = s1.replace_schema_metadata({**s1.schema.metadata, v2.KEY: base64.b64encode(bs.getvalue().to_pybytes())})
check("reader refuses: encoded schema above the limit", raises(lambda: v2.from_v2(sbig, POS)))
ef = pa.field("item", F32, metadata={b"ARROW:extension:name": b"arrow.uuid"})
hid = one([5]); hid = hid.set_column(3, hid.schema.field(3), pa.chunked_array([pa.ListArray.from_arrays([0, 1], pa.array([1.0], F32), type=pa.list_(ef))]))
sh = v2.to_v2(hid, POS)
check("writer: element metadata hidden in the arrays does not reach the file", same(hid.cast(one([5]).schema), v2.from_v2(via_parquet(sh), POS))
      and not any(fl.metadata for fl in [sh.schema.field(3).type.value_field]))
nn = one([5]); nn = nn.cast(nn.schema.set(0, nn.schema.field(0).with_nullable(False)))
snn = v2.to_v2(nn, POS)
snn = snn.set_column(0, snn.schema.field(0), pa.nulls(1, pa.uint32()))
check("writer refuses: null in a field the published schema declares not nullable", refused(nn.set_column(0, nn.schema.field(0), pa.nulls(1, pa.uint32()))) is not None)
nl = one([5]); fe = nl.schema.field("energy")
nl = nl.cast(nl.schema.set(3, fe.with_type(pa.list_(fe.type.value_field.with_nullable(False)))))
nl = nl.set_column(3, nl.schema.field(3), pa.ListArray.from_arrays([0, 1], pa.array([None], F32), type=nl.schema.field(3).type))
check("writer refuses: null element in a list whose elements are declared not nullable", refused(nl) is not None)
mo = one([5])
mo = mo.drop_columns([]).set_column(2, "cell_id", pa.array([[IDS[0], IDS[1], IDS[2]]], type=pa.list_(U64)))
for k, n in ((1, "detector"), (3, "energy"), (7, "time")):
    mo = mo.set_column(k, n, pa.array([[9, 9, 9] if n == "detector" else [1.0, 1.0, 1.0]], type=mo.schema.field(n).type))
for k, n in enumerate("xyz"):
    mo = mo.set_column(4 + k, n, pa.array([list(XYZ[k, :3])], type=pa.list_(F32)))
bad_ids = pa.ListArray.from_arrays(pa.array([0, 3]), pa.ListArray.from_arrays(pa.array([0, 2, 1, 3], pa.int32()), pa.array([5, 6, 7], U64)))
bad_en = pa.ListArray.from_arrays(pa.array([0, 3]), pa.ListArray.from_arrays(pa.array([0, 2, 1, 3], pa.int32()), pa.array([1.0, 1.0, 1.0], F32)))
mo = mo.set_column(8, "contrib_particle_ids", bad_ids).set_column(9, "contrib_energies", bad_en)
why = refused(mo) or ""
check("writer refuses: contribution offsets that fall", "validation" in why, why[:60])
m1 = s1.schema.metadata
for nm, key, first in (("position hash", v2.KEY_POS, other[2].encode()), ("schema", v2.KEY, m1[v2.KEY])):
    kv = pa.KeyValueMetadata([(k, v) for k, v in m1.items() if k != key] + [(key, first), (key, m1[key])])
    dup = pa.Table.from_arrays(s1.columns, schema=s1.schema.with_metadata(kv))
    try:
        v2.from_v2(via_parquet(dup), POS); why = ""
    except v2.Unsupported as e:
        why = str(e)
    check("reader refuses: repeated %s key in the file metadata" % nm, "repeated keys" in why, why[:40])
extra = pa.Table.from_arrays(s1.columns, schema=s1.schema.with_metadata({**m1, b"ARROW:schema": base64.b64encode(s1.schema.serialize().to_pybytes())}))
check("reader refuses: an extra ARROW:schema key in the stored metadata", raises(lambda: v2.from_v2(extra, POS)))
check("the same table through Parquet: one Arrow schema read back, published table returned", sorted(via_parquet(extra).schema.metadata) == sorted(m1)
      and same(one([5, 9]), v2.from_v2(via_parquet(extra), POS)))
em = one([5]); em = em.set_column(0, em.schema.field(0).with_metadata({}), em[0])
check("writer refuses: empty field metadata", refused(em) is not None)
bad64 = pa.Table.from_arrays(s1.columns, schema=s1.schema.with_metadata({**m1, v2.KEY: b"!" + m1[v2.KEY]}))
check("reader refuses: a character outside base64 in the encoded schema", raises(lambda: v2.from_v2(bad64, POS)))
pe = os.path.join(D, "extra.parquet"); pq.write_table(extra, pe)
check("extra ARROW:schema key written to a file: read_calo_cells refuses it", raises(lambda: v2.read_calo_cells(pe, POS)))
raw = base64.b64decode(m1[v2.KEY])
for nm, val in (("a changed end marker", base64.b64encode(raw[:-8] + b"\xff" * 8)), ("eight bytes of 0xff", base64.b64encode(b"\xff" * 8)),
                ("bytes after the stream", base64.b64encode(raw + b"\x00" * 8))):
    bs_ = pa.Table.from_arrays(s1.columns, schema=s1.schema.with_metadata({**m1, v2.KEY: val}))
    check("reader refuses: encoded schema with " + nm, raises(lambda: v2.from_v2(bs_, POS)))
pad = pa.Table.from_arrays(s1.columns, schema=s1.schema.with_metadata({**m1, v2.KEY: m1[v2.KEY] + b"="}))
check("reader refuses: excess base64 padding", raises(lambda: v2.from_v2(pad, POS)))
os.environ["ARROW_PRE_0_15_IPC_FORMAT"] = "1"
s_legacy = v2.to_v2(one([5, 9]), POS)
del os.environ["ARROW_PRE_0_15_IPC_FORMAT"]
check("file written with ARROW_PRE_0_15_IPC_FORMAT=1 reads back without it", same(one([5, 9]), v2.from_v2(s_legacy, POS)))
sx = s1.replace_schema_metadata({**m1, b"extra": b"1"})
# a file whose ARROW:schema entry carries an extra key that the footer metadata does not
footer_kv = {**m1, b"ARROW:schema": base64.b64encode(sx.schema.serialize().to_pybytes())}
bad_path = os.path.join(D, "footer_bad.parquet")
w = pq.ParquetWriter(bad_path, s1.schema, store_schema=False)
w.write_table(s1); w.add_key_value_metadata(footer_kv); w.close()
pf_ = pq.ParquetFile(bad_path)
check("test setup: the extra key is seen through schema_arrow only", b"extra" in (pf_.schema_arrow.metadata or {}) and b"extra" not in (pf_.read().schema.metadata or {}),
      str(sorted(pf_.schema_arrow.metadata or {})))
check("reader refuses: ARROW:schema and footer metadata disagree", raises(lambda: v2.read_calo_cells(bad_path, POS)))
sd = s1.replace_schema_metadata(pa.KeyValueMetadata([*m1.items(), (v2.KEY_POS, b"wrong")]))
dup_path = os.path.join(D, "footer_dup.parquet")
w = pq.ParquetWriter(dup_path, s1.schema, store_schema=False)
w.write_table(s1); w.add_key_value_metadata({**m1, b"ARROW:schema": base64.b64encode(sd.schema.serialize().to_pybytes())}); w.close()
check("reader refuses: a repeated hash key inside ARROW:schema only", raises(lambda: v2.read_calo_cells(dup_path, POS)))
check("reader refuses: null in a field the published schema declares not nullable", raises(lambda: v2.from_v2(snn, POS)))
check("reader: two one-cell events unchanged", same(two, v2.from_v2(s2, POS)))
ob = lambda x: v2._ordered(np.array([x], np.float32).view(np.uint32))[0]
check("ordered bits: -0 and +0 equal, subnormals two steps apart", ob(-0.0) == ob(0.0) and ob(1e-45) - ob(-1e-45) == 2 and ob(np.nextafter(np.float32(1), np.float32(2))) - ob(1.0) == 1)
st = lambda a, b: int(v2._steps(np.array([a], np.float32).view(np.uint32), np.array([b], np.float32).view(np.uint32))[0])
check("float32 steps: identical inf 0, inf against finite and NaN against NaN of other bits capped",
      st(np.inf, np.inf) == 0 and st(np.inf, 1.0) == 1000 and st(np.inf, -np.inf) == 1000 and st(-0.0, 0.0) == 0 and st(1.0, np.nextafter(np.float32(1), np.float32(2))) == 1
      and int(v2._steps(np.array([0x7FC00000], np.uint32), np.array([0x7FC00001], np.uint32))[0]) == 1000)
for name, f in (("cell_id as int64", lambda: pa.table({"cell_id": pa.array([1], pa.int64()), "x": pa.array([0.0], F32), "y": pa.array([0.0], F32), "z": pa.array([0.0], F32)})),
                ("x as float64", lambda: pa.table({"cell_id": pa.array([1], U64), "x": pa.array([0.0], pa.float64()), "y": pa.array([0.0], F32), "z": pa.array([0.0], F32)})),
                ("null in z", lambda: pa.table({"cell_id": pa.array([1], U64), "x": pa.array([0.0], F32), "y": pa.array([0.0], F32), "z": pa.array([None], F32)}))):
    pq.write_table(f(), os.path.join(D, "p5.parquet"))
    try:
        v2.load_positions(os.path.join(D, "p5.parquet")); ok = False
    except v2.Unsupported:
        ok = True
    check("position table refused: " + name, ok)
for name, ids in (("empty", np.zeros(0, np.uint64)), ("not sorted near 2^53", np.array([2 ** 53 + 1, 2 ** 53], np.uint64)), ("repeated id", np.array([4, 4], np.uint64))):
    try:
        v2.load_positions(postab(ids, np.zeros((3, len(ids)), np.float32), "p4.parquet")); ok = False
    except v2.Unsupported:
        ok = True
    check("position table refused: " + name, ok)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
