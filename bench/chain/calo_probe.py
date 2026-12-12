#!/usr/bin/env python3
"""Size and write cost of calo_cells in the layout of calo_cells_v2.py (or, with --layout particles, of truth/particles in the
layout of particles_v2.py), with a check that the reader returns the published table.

    calo_probe.py <table dir> <positions.parquet, or - for particles> <out dir> --result r.json --events N --rows-per-file R
                  [--layout calo|particles] [--level L] [--procs P]

The encodings are chosen per leaf column on the first file (as compact_copy.py --choose) and applied to all files. Per file:
the published write (Snappy) and the stored write go to memory, timed; the transform is timed apart; the stored bytes are saved,
read back with read_calo_cells (position table already in memory, so its load is not in the read time), and compared with
the published table: schema with metadata, and the SHA-256 of each column re-serialised as one Arrow IPC stream (decoded
values with their bit patterns; chunk boundaries are not compared). Encodings in the written metadata are checked as in compact_copy.py. Ends with 1 if a check fails.
"""
import argparse
import glob
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calo_cells_v2 as v2            # noqa: E402
import compact_copy as cc             # noqa: E402
import particles_v2 as pv2            # noqa: E402
import calo_clusters_v2 as clv2       # noqa: E402

POS = None
LAYOUT = "calo"
CELLS = (None, None)      # clusters: calo_cells dirs for writing (published) and for reading back (stored by calo_cells_v2)


def init(path, layout="calo", cells=(None, None)):
    global POS, LAYOUT, CELLS
    LAYOUT, CELLS = layout, cells
    POS = v2.load_positions(path) if layout == "calo" else None


def partner(d, src):
    """The file in d for the same events as src (same events<first>-<last> name part)."""
    tok = os.path.basename(src).split(".")[-2]
    m = [f for f in glob.glob(os.path.join(d, "*.parquet")) if os.path.basename(f).split(".")[-2] == tok]
    if len(m) != 1:
        raise SystemExit("no single calo_cells file for %s in %s" % (src, d))
    return m[0]


def write_v2(t, src):
    if LAYOUT == "calo":
        return v2.to_v2(t, POS)
    if LAYOUT == "particles":
        return pv2.to_v2(t)
    return clv2.to_v2(t, pq.read_table(partner(CELLS[0], src), columns=["event_id", "cell_id"]))


def read_v2(path, src):
    if LAYOUT == "calo":
        return v2.read_calo_cells(path, POS)
    if LAYOUT == "particles":
        return pv2.read_particles(path)
    return clv2.read_calo_clusters(path, partner(CELLS[1], src))


def one(job):
    src, dst, level, choice = job
    t = pq.read_table(src)
    c0 = time.process_time()
    s = write_v2(t, src)
    c1 = time.process_time()
    opts, expect = cc.options(choice, level)
    b1, b2 = pa.BufferOutputStream(), pa.BufferOutputStream()
    c2 = time.process_time()
    pq.write_table(t, b1, compression="snappy")
    c3 = time.process_time()
    pq.write_table(s, b2, **opts)
    c4 = time.process_time()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "xb") as f:                 # new files only: an existing name, or a hard link to an input, is not overwritten
        f.write(b2.getvalue().to_pybytes())
    md = pq.ParquetFile(dst).metadata
    enc_bad, cols = set(), {}
    for g in range(md.num_row_groups):          # the requested encoding must be listed in every row group
        here = {}
        for c in range(md.num_columns):
            x = md.row_group(g).column(c)
            here[x.path_in_schema] = set(x.encodings)
            top = x.path_in_schema.split(".")[0]
            cols[top] = cols.get(top, 0) + x.total_compressed_size
        enc_bad |= {p for p, e in expect.items() if e not in here.get(p, ())}
    enc_bad = sorted(enc_bad)
    c5 = time.process_time()
    r = read_v2(dst, src)
    c6 = time.process_time()
    bad = [] if r.schema.equals(t.schema, check_metadata=True) else ["schema"]
    bad += [c for c in t.schema.names if cc.ipc(t[c]) != cc.ipc(r[c])]
    fl = lambda n: len(s[n].combine_chunks().flatten())
    if LAYOUT == "particles":
        fixes = {n: fl(n + "_fix_at") for n in pv2.DERIVED}
        fixes.update(particles=fl("vertex_index"), vertex_table=fl("vtx_x"), endpoints_by_index=int((s["endpoint_index"].combine_chunks()
                     .flatten().to_numpy() >= 0).sum()), endpoint_fix=fl("endpoint_x_fix"))
    elif LAYOUT == "clusters":
        fixes = dict(references=len(s["cell_index"].combine_chunks().flatten().flatten()), cell_ids_fix=fl("cell_ids_fix"))
    else:
        fixes = {}
    return dict(file=os.path.basename(src), rows=t.num_rows, corrections=fixes, on_disk=os.path.getsize(src), stored=os.path.getsize(dst),
                cpu_transform=c1 - c0, cpu_published=c3 - c2, cpu_stored=c4 - c3, cpu_read=c6 - c5, bad=bad,
                encodings_not_applied=enc_bad, column_bytes=cols)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("positions")
    ap.add_argument("out")
    ap.add_argument("--result", required=True)
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--rows-per-file", type=int, required=True)
    ap.add_argument("--level", type=int, default=9)
    ap.add_argument("--procs", type=int, default=8)
    ap.add_argument("--layout", choices=["calo", "particles", "clusters"], default="calo")
    ap.add_argument("--cells-published", help="clusters: dir of the published calo_cells files (for writing)")
    ap.add_argument("--cells-stored", help="clusters: dir of the calo_cells files stored by calo_cells_v2.py (for reading back)")
    a = ap.parse_args()
    if (a.layout != "calo") != (a.positions == "-"):
        sys.exit("the position table is given for calo and only for calo (- otherwise)")
    if (a.layout == "clusters") != bool(a.cells_published and a.cells_stored):
        sys.exit("--cells-published and --cells-stored are given for clusters and only for clusters")
    cells = (a.cells_published, a.cells_stored)
    src, out = os.path.realpath(a.src), os.path.realpath(a.out)
    if out == src or out.startswith(src + os.sep) or src.startswith(out + os.sep):
        sys.exit("output and input overlap")
    res = os.path.realpath(a.result)
    if res == src or res.startswith(src + os.sep) or res.startswith(out + os.sep) or (a.positions != "-" and res == os.path.realpath(a.positions)):
        sys.exit("result path inside the input or on the position table")
    if os.path.lexists(a.result):
        sys.exit("result exists: %s" % a.result)              # checked before the work; the final write also refuses existing names
    files = sorted(glob.glob(os.path.join(src, "*.parquet")))
    rows = [pq.ParquetFile(f).metadata.num_rows for f in files]
    if not files or set(rows) != {a.rows_per_file} or sum(rows) != a.events:
        sys.exit("input: %d files with rows %s, expected %d events in files of %d" % (len(files), rows, a.events, a.rows_per_file))
    init(a.positions, a.layout, cells)
    first = write_v2(pq.read_table(files[0]), files[0])
    choice, trial, cpu_choose = cc.choose(first, a.level)      # timed as in compact_copy.py: without the read and the transform
    jobs = [(f, os.path.join(out, os.path.basename(f)), a.level, choice) for f in files]
    t0 = time.time()
    with ProcessPoolExecutor(a.procs, initializer=init, initargs=(a.positions, a.layout, cells)) as ex:
        per = list(ex.map(one, jobs))
    wall = time.time() - t0
    tot = {k: sum(r[k] for r in per) for k in ("on_disk", "stored", "cpu_transform", "cpu_published", "cpu_stored", "cpu_read")}
    colb = {}
    for r in per:
        for k, v in r["column_bytes"].items():
            colb[k] = colb.get(k, 0) + v
    bad = [(r["file"], r["bad"]) for r in per if r["bad"]]
    enc = [(r["file"], r["encodings_not_applied"]) for r in per if r["encodings_not_applied"]]
    ev = a.events
    json.dump(dict(layout=a.layout, level=a.level, events=ev, wall_s=wall, cpu_choose_s=cpu_choose, chosen=choice, trial_sizes=trial, totals=tot,
                   column_bytes=colb, bad=bad, encodings_not_applied=enc, per_file=per), open(a.result, "x"), indent=1)
    print({"calo": "calo_cells", "particles": "truth/particles", "clusters": "calo_clusters"}[a.layout] + " v2, level %d: %d files, %d events: on disk %.3f MB per event, stored %.3f; CPU s per event: transform %.4f, "
          "published write %.4f, stored write %.4f, read back %.4f; choice %.0f CPU s; %d files differ, %d with an encoding not applied"
          % (a.level, len(per), ev, tot["on_disk"] / ev / 1e6, tot["stored"] / ev / 1e6, tot["cpu_transform"] / ev, tot["cpu_published"] / ev,
             tot["cpu_stored"] / ev, tot["cpu_read"] / ev, cpu_choose, len(bad), len(enc)))
    if per[0]["corrections"]:
        print("counts: " + ", ".join("%s %d" % (n, sum(r["corrections"][n] for r in per)) for n in per[0]["corrections"]))
    print("stored MB per event by column: " + ", ".join("%s %.4f" % (k, v / ev / 1e6) for k, v in sorted(colb.items(), key=lambda x: -x[1])))
    return 1 if bad or enc else 0


if __name__ == "__main__":
    sys.exit(main())
