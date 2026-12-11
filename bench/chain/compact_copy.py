#!/usr/bin/env python3
"""A lossless compact copy of published Parquet files, and what writing it costs.   (in the pinned image)

    compact_copy.py <published dir> <out dir> --result r.json [--procs N] [--level L]

For every file: read it once, then write the table to memory with the published settings (Snappy, dictionaries) and to <out dir>
with the compact settings (zstd at --level, byte-stream split and no dictionary for floating-point columns, dictionaries for the
rest). The CPU time of each write is measured in the process, so the difference is the cost of writing the compact copy directly
in packaging. Each copy is read back and every column is compared with the original by the bytes of its Arrow IPC form (NaN-safe).
The result holds, per table, the bytes on disk, of the published write and of the compact copy, and the CPU seconds of both writes.
Ends with 1 if a column or the schema differs.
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


def ipc(a):
    s = pa.BufferOutputStream()
    w = pa.ipc.new_stream(s, pa.schema([("x", a.type)]))
    w.write_table(pa.table({"x": a.combine_chunks()}))
    w.close()
    return hashlib.sha256(s.getvalue().to_pybytes()).hexdigest()


def is_float(t):
    while pa.types.is_list(t) or pa.types.is_large_list(t):
        t = t.value_type
    return pa.types.is_floating(t)


def compact_options(schema, level):
    fl = [f.name for f in schema if is_float(f.type)]
    return dict(compression="zstd", compression_level=level, use_dictionary=[n for n in schema.names if n not in fl],
                column_encoding={n: "BYTE_STREAM_SPLIT" for n in fl})


def one(job):
    src, dst, level = job
    t = pq.read_table(src)
    buf = pa.BufferOutputStream()
    c0 = time.process_time()
    pq.write_table(t, buf, compression="snappy")
    c1 = time.process_time()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    pq.write_table(t, dst, **compact_options(t.schema, level))
    c2 = time.process_time()
    u = pq.read_table(dst)
    bad = [] if u.schema.equals(t.schema, check_metadata=True) else ["schema"]
    bad += [c for c in t.schema.names if not t[c].equals(u[c]) and ipc(t[c]) != ipc(u[c])]  # equals() is False for NaN
    return dict(file=src, table="/".join(src.split("/")[-3:-1]), rows=t.num_rows, on_disk=os.path.getsize(src),
                published_write=buf.getvalue().size, compact=os.path.getsize(dst), cpu_published=c1 - c0, cpu_compact=c2 - c1, bad=bad)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--result", required=True)
    ap.add_argument("--procs", type=int, default=32)
    ap.add_argument("--level", type=int, default=9)
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.src, "**", "*.parquet"), recursive=True), key=os.path.getsize, reverse=True)
    jobs = [(f, os.path.join(a.out, os.path.relpath(f, a.src)), a.level) for f in files]
    t0 = time.time()
    with ProcessPoolExecutor(a.procs) as ex:
        rows = list(ex.map(one, jobs))
    wall = time.time() - t0
    tables = {}
    for r in rows:
        s = tables.setdefault(r["table"], dict(files=0, rows=0, on_disk=0, published_write=0, compact=0, cpu_published=0.0, cpu_compact=0.0))
        s["files"] += 1
        for k in ("rows", "on_disk", "published_write", "compact", "cpu_published", "cpu_compact"):
            s[k] += r[k]
    bad = [(r["file"], r["bad"]) for r in rows if r["bad"]]
    json.dump(dict(level=a.level, procs=a.procs, wall_s=wall, files=len(rows), tables=tables, bad=bad, per_file=rows), open(a.result, "w"), indent=1)
    ev = max(s["rows"] for s in tables.values())
    tot = {k: sum(s[k] for s in tables.values()) for k in ("on_disk", "published_write", "compact", "cpu_published", "cpu_compact")}
    print("%d files, %d events: on disk %.3f MB per event, compact %.3f; write CPU %.4f s per event published, %.4f compact; %d differ"
          % (len(rows), ev, tot["on_disk"] / ev / 1e6, tot["compact"] / ev / 1e6, tot["cpu_published"] / ev, tot["cpu_compact"] / ev, len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
