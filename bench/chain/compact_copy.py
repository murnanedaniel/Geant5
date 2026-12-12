#!/usr/bin/env python3
"""A lossless compact copy of published Parquet files, and what writing it costs.   (in the pinned image)

    compact_copy.py <published dir> <out dir> --result r.json --events N [--procs P] [--level L] [--choose]

Settings are given per leaf column of the Parquet schema (paths such as energy.list.element), because Arrow applies
encodings and dictionaries by leaf path; top-level names of list columns are not matched.
  fixed (default): zstd at --level; byte-stream split without dictionary for floating-point leaves, PLAIN for boolean leaves,
            dictionaries for the rest.
  --choose: for each table, take its first file (in name order). For every leaf, write its top-level column alone, with the
            other leaves of that column at the fixed settings and this leaf at each candidate encoding, and keep the smallest.
            The choice is then applied to all files of that table. Candidates: dictionary, PLAIN, BYTE_STREAM_SPLIT (floats and
            integers), DELTA_BINARY_PACKED (integers); PLAIN only for booleans. The time of the choice is reported apart.
For every file, both writes go to memory and are timed in the process: the published settings (Snappy, dictionaries) and the
compact settings. The difference is the additional CPU time of the compact serialisation; it is not a measurement of a packaging run.
The compact bytes are then saved to <out dir>. Checks per file: the encodings in the written metadata include the requested one for every leaf; the copy, read
back, has the same schema with metadata, and every column has the same Arrow IPC bytes as the original. Before anything runs:
the input holds files of exactly the tables in --tables, the output does not overlap the input, and every table has the
same number of rows (= --events). Event ids are checked by published_rows.py, which the job scripts run before.
Ends with 1 if a check fails.
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import pyarrow as pa
import pyarrow.parquet as pq

FLOAT = ("FLOAT", "DOUBLE")
INT = ("INT32", "INT64")


def ipc(a):
    s = pa.BufferOutputStream()
    w = pa.ipc.new_stream(s, pa.schema([("x", a.type)]))
    w.write_table(pa.table({"x": a.combine_chunks()}))
    w.close()
    return hashlib.sha256(s.getvalue().to_pybytes()).hexdigest()


def leaves(schema):
    """(leaf path, physical type) of every Parquet column of an Arrow schema."""
    buf = pa.BufferOutputStream()
    pq.write_table(schema.empty_table(), buf)
    s = pq.ParquetFile(pa.BufferReader(buf.getvalue())).schema
    return [(s.column(i).path, s.column(i).physical_type) for i in range(len(s))]


def options(choice, level):
    """choice: {leaf path: 'DICT' or an encoding}. Returns write options and the encoding expected per leaf."""
    dic = [p for p, e in choice.items() if e == "DICT"]
    enc = {p: e for p, e in choice.items() if e != "DICT"}
    return dict(compression="zstd", compression_level=level, use_dictionary=dic, column_encoding=enc), \
        {p: ("RLE_DICTIONARY" if e == "DICT" else e) for p, e in choice.items()}


def fixed_choice(schema):
    return {p: ("BYTE_STREAM_SPLIT" if t in FLOAT else "PLAIN" if t == "BOOLEAN" else "DICT") for p, t in leaves(schema)}


def candidates(ptype):
    if ptype in FLOAT:
        return ["DICT", "PLAIN", "BYTE_STREAM_SPLIT"]
    if ptype in INT:
        return ["DICT", "PLAIN", "BYTE_STREAM_SPLIT", "DELTA_BINARY_PACKED"]
    if ptype == "BOOLEAN":
        return ["PLAIN"]
    return ["DICT", "PLAIN"]


def choose(src, level):
    """Per leaf, the smallest candidate on this file. Columns are written alone (top-level column with all its leaves)."""
    t = src if isinstance(src, pa.Table) else pq.read_table(src)   # a table, or a path
    c0 = time.process_time()
    out, sizes = {}, {}
    for name in t.schema.names:
        sub = t.select([name])
        for path, ptype in leaves(sub.schema):
            best = None
            for e in candidates(ptype):
                ch = fixed_choice(sub.schema)
                ch[path] = e
                b = pa.BufferOutputStream()
                pq.write_table(sub, b, **options(ch, level)[0])
                n = b.getvalue().size
                sizes.setdefault(path, {})[e] = n
                if best is None or n < best[1]:
                    best = (e, n)
            out[path] = best[0]
    return out, sizes, time.process_time() - c0


def one(job):
    src, dst, level, choice = job
    t = pq.read_table(src)
    if choice is None:
        choice = fixed_choice(t.schema)
    opts, expect = options(choice, level)
    b1, b2 = pa.BufferOutputStream(), pa.BufferOutputStream()
    c0 = time.process_time()
    pq.write_table(t, b1, compression="snappy")
    c1 = time.process_time()
    pq.write_table(t, b2, **opts)
    c2 = time.process_time()
    data = b2.getvalue()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(data.to_pybytes())
    md = pq.ParquetFile(dst).metadata
    got, enc_bad = {}, set()
    for g in range(md.num_row_groups):          # the requested encoding must be listed in every row group
        here = {}
        for c in range(md.num_columns):
            cc = md.row_group(g).column(c)
            here[cc.path_in_schema] = set(cc.encodings)
            got.setdefault(cc.path_in_schema, set()).update(cc.encodings)
        enc_bad |= {p for p, e in expect.items() if e not in here.get(p, ())}
    enc_bad = sorted(enc_bad)
    u = pq.read_table(dst)
    bad = [] if u.schema.equals(t.schema, check_metadata=True) else ["schema"]
    bad += [c for c in t.schema.names if ipc(t[c]) != ipc(u[c])]
    return dict(file=os.path.basename(src), table="/".join(src.split("/")[-3:-1]), rows=t.num_rows, on_disk=os.path.getsize(src),
                published_write=b1.getvalue().size, compact=os.path.getsize(dst), cpu_published=c1 - c0, cpu_compact=c2 - c1,
                bad=bad, encodings_not_applied=enc_bad, encodings={p: sorted(e) for p, e in got.items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--result", required=True)
    ap.add_argument("--events", type=int, required=True, help="rows every table must hold")
    ap.add_argument("--procs", type=int, default=32)
    ap.add_argument("--level", type=int, default=9)
    ap.add_argument("--choose", action="store_true")
    ap.add_argument("--rows-per-file", type=int, help="every input file must hold this many rows")
    ap.add_argument("--tables", default="reco/calo_cells,reco/calo_clusters,reco/pfos,reco/tracker_hits,reco/tracks,reco/truth_tracks,"
                    "reco/vertices,truth/generator_particles,truth/particles,truth/tracker_simhits", help="comma-separated; 'any' skips the check")
    a = ap.parse_args()
    src, out = os.path.realpath(a.src), os.path.realpath(a.out)
    if out == src or out.startswith(src + os.sep) or src.startswith(out + os.sep):
        sys.exit("output and input overlap")
    files = sorted(glob.glob(os.path.join(src, "**", "*.parquet"), recursive=True))
    if not files:
        sys.exit("no Parquet files under %s" % src)
    rows = {}
    for f in files:
        k = "/".join(f.split("/")[-3:-1])
        n = pq.ParquetFile(f).metadata.num_rows
        if a.rows_per_file is not None and n != a.rows_per_file:
            sys.exit("%s holds %d rows, not %d" % (f, n, a.rows_per_file))
        rows[k] = rows.get(k, 0) + n
    if a.tables != "any" and set(rows) != set(a.tables.split(",")):
        sys.exit("tables differ from --tables: %s" % sorted(set(rows) ^ set(a.tables.split(","))))
    if set(rows.values()) != {a.events}:
        sys.exit("rows per table differ from %d: %s" % (a.events, rows))
    first = {}
    for f in files:
        first.setdefault("/".join(f.split("/")[-3:-1]), f)
    chosen, trial, cpu_choose = {}, {}, 0.0
    if a.choose:
        with ProcessPoolExecutor(min(a.procs, len(first))) as ex:
            for k, (c, s, cpu) in zip(first, ex.map(choose, first.values(), [a.level] * len(first))):
                chosen[k], trial[k] = c, s
                cpu_choose += cpu
    jobs = [(f, os.path.join(out, os.path.relpath(f, src)), a.level, chosen.get("/".join(f.split("/")[-3:-1])))
            for f in sorted(files, key=os.path.getsize, reverse=True)]
    t0 = time.time()
    with ProcessPoolExecutor(a.procs) as ex:
        per = list(ex.map(one, jobs))
    wall = time.time() - t0
    tables = {}
    for r in per:
        s = tables.setdefault(r["table"], dict(files=0, rows=0, on_disk=0, published_write=0, compact=0, cpu_published=0.0, cpu_compact=0.0))
        s["files"] += 1
        for k in ("rows", "on_disk", "published_write", "compact", "cpu_published", "cpu_compact"):
            s[k] += r[k]
    bad = [(r["table"], r["file"], r["bad"]) for r in per if r["bad"]]
    enc = [(r["table"], r["file"], r["encodings_not_applied"]) for r in per if r["encodings_not_applied"]]
    json.dump(dict(level=a.level, mode="choose" if a.choose else "fixed", procs=a.procs, wall_s=wall, files=len(per), events=a.events,
                   tables=tables, bad=bad, encodings_not_applied=enc, chosen=chosen, trial_sizes=trial, cpu_choose_s=cpu_choose,
                   per_file=per), open(a.result, "w"), indent=1)
    ev = a.events
    tot = {k: sum(s[k] for s in tables.values()) for k in ("on_disk", "published_write", "compact", "cpu_published", "cpu_compact")}
    cc = tables.get("reco/calo_cells", {})
    print("%s, level %d: %d files, %d events: on disk %.3f MB per event, compact %.3f (calo_cells %.3f -> %.3f); write CPU %.4f s per event "
          "published, %.4f compact (both to memory); choice %.0f CPU s; %d files differ, %d files with an encoding not applied"
          % ("choose" if a.choose else "fixed", a.level, len(per), ev, tot["on_disk"] / ev / 1e6, tot["compact"] / ev / 1e6,
             cc.get("on_disk", 0) / ev / 1e6, cc.get("compact", 0) / ev / 1e6, tot["cpu_published"] / ev, tot["cpu_compact"] / ev,
             cpu_choose, len(bad), len(enc)))
    return 1 if bad or enc else 0


if __name__ == "__main__":
    sys.exit(main())
