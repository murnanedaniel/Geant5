#!/usr/bin/env python3
"""Size and error of keeping fewer float32 mantissa bits, for Daniel's decision. Analysis only: nothing is written but the result.

    precision.py <published parquet dir> --chunk <events token, e.g. events0000000-0000999> --result r.json [--procs P]

For each column below, on one chunk, the values are rounded to nearest (ties to even) with 10, 13 or 16 of the 23 mantissa
bits; NaN and infinities are kept. Each version of the column is written alone with zstd level 9 under three encodings
(dictionary, plain, byte stream split) and the smallest is taken, as the per-column choice of compact_copy.py would.
Reported per column and bits: MB per event saved against the 23-bit column, the largest relative error over finite nonzero
values (and the largest absolute error), and for calo_cells energy the relative change of the cell energy sum of each
cluster (calo_clusters cell_ids, cells found in calo_cells of the same event), for contrib_energies the change of the sum of
contributions per cell.
"""
import argparse
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calo_clusters_v2 as clv2      # noqa: E402

COLUMNS = {"reco/calo_cells": ("contrib_energies", "energy", "time"),
           "truth/particles": ("px", "py", "pz", "vx", "vy", "vz", "endpoint_x", "endpoint_y", "endpoint_z",
                               "endpoint_px", "endpoint_py", "endpoint_pz")}
BITS = (16, 13, 10)


def round_bits(x, m):
    """float32 array rounded to nearest, ties to even, keeping m mantissa bits; NaN and inf unchanged."""
    b = np.ascontiguousarray(x, np.float32).view(np.uint32).astype(np.uint64)
    s = 23 - m
    lsb = (b >> s) & 1
    r = ((b + (1 << (s - 1)) - 1 + lsb) >> s) << s
    out = r.astype(np.uint32).view(np.float32)
    keep = ~np.isfinite(x)
    out[keep] = x[keep]
    return out


def leaf_list(col):
    """(nesting offsets from outer to inner, flat float32 values) of a list<float> or list<list<float>> column."""
    a = col.combine_chunks()
    offs = []
    while pa.types.is_list(a.type):
        if a.null_count:
            raise SystemExit("nulls in a list level: the study keeps no validity masks")
        offs.append(np.asarray(a.offsets))
        a = a.flatten()
    if a.null_count:
        raise SystemExit("null values: the study keeps no validity masks")
    return offs, a.to_numpy(zero_copy_only=False).astype(np.float32)


def rebuild(offs, v):
    a = pa.array(v, type=pa.float32())
    for o in reversed(offs):
        a = pa.ListArray.from_arrays(pa.array(o), a)
    return a


def size(arr):
    path = "c" + ".list.element" * (str(arr.type).count("list<"))
    best = None
    for enc in ("DICT", "PLAIN", "BYTE_STREAM_SPLIT"):
        b = pa.BufferOutputStream()
        t = pa.table({"c": arr})
        if enc == "DICT":
            pq.write_table(t, b, compression="zstd", compression_level=9, use_dictionary=True)
        else:
            pq.write_table(t, b, compression="zstd", compression_level=9, use_dictionary=False, column_encoding={path: enc})
        n = b.getvalue().size
        best = n if best is None else min(best, n)
    return best


def rel_change(s0, s1):
    """Largest and median |s1 - s0| / |s0| over finite nonzero s0, and their count; None for an empty selection."""
    ok = np.isfinite(s0) & (s0 != 0) & np.isfinite(s1)
    if not ok.any():
        return None, None, 0
    rel = np.abs(s1[ok] - s0[ok]) / np.abs(s0[ok])
    return float(rel.max()), float(np.median(rel)), int(ok.sum())


def one(job):
    path, col, events = job
    offs, v = leaf_list(pq.read_table(path, columns=[col])[col])
    base = size(rebuild(offs, v))
    fin = np.isfinite(v) & (v != 0)
    out = {"base_mb_per_event": base / events / 1e6}
    for m in BITS:
        r = round_bits(v, m)
        d = np.abs(r[fin].astype(np.float64) - v[fin])
        out[m] = dict(saved_mb_per_event=(base - size(rebuild(offs, r))) / events / 1e6,
                      max_rel_error=float((d / np.abs(v[fin].astype(np.float64))).max()) if fin.any() else 0.0,
                      max_abs_error=float(d.max()) if fin.any() else 0.0)
    if col == "contrib_energies":                      # effect on the sum of contributions of each cell
        inner = offs[1]
        cell = np.repeat(np.arange(len(inner) - 1), np.diff(inner))
        s0 = np.bincount(cell, weights=v.astype(np.float64), minlength=len(inner) - 1)
        for m in BITS:
            s1 = np.bincount(cell, weights=round_bits(v, m).astype(np.float64), minlength=len(inner) - 1)
            mx, md, n = rel_change(s0, s1)
            out[m].update(cell_sum_rel_change_max=mx, cell_sum_rel_change_median=md, cell_sums=n)
    return path, col, out


def cluster_effect(cells_path, clusters_path):
    """Relative change of the cell energy sum per cluster when calo_cells energy keeps m mantissa bits."""
    c = pq.read_table(cells_path, columns=["event_id", "cell_id", "energy"])
    k = pq.read_table(clusters_path, columns=["event_id", "cell_ids"])
    if not np.array_equal(c["event_id"].to_numpy(), k["event_id"].to_numpy()):
        raise SystemExit("calo_cells and calo_clusters do not hold the same events in the same order")
    if not np.array_equal(np.asarray(c["energy"].combine_chunks().offsets), np.asarray(c["cell_id"].combine_chunks().offsets)):
        raise SystemExit("calo_cells energy not parallel to cell_id")
    co = np.asarray(c["cell_id"].combine_chunks().offsets, np.int64)
    cid = c["cell_id"].combine_chunks().flatten().to_numpy()
    e = c["energy"].combine_chunks().flatten().to_numpy().astype(np.float32)
    outer = k["cell_ids"].combine_chunks()
    clo = np.asarray(outer.offsets, np.int64)
    inner = outer.flatten()
    io = np.asarray(inner.offsets, np.int64)
    rid = inner.flatten().to_numpy()
    ro = io[clo]
    idx = clv2._encode(co - co[0], cid, ro - ro[0], rid)
    rev = np.repeat(np.arange(len(clo) - 1), np.diff(ro))
    found = idx >= 0
    gi = (co[:-1] - co[0])[rev[found]] + idx[found]
    clus = np.repeat(np.arange(len(io) - 1), np.diff(io))[found]
    s0 = np.bincount(clus, weights=e[gi].astype(np.float64), minlength=len(io) - 1)
    res = dict(references=int(len(rid)), found=int(found.sum()), clusters=int(len(io) - 1))
    for m in BITS:
        s1 = np.bincount(clus, weights=round_bits(e, m)[gi].astype(np.float64), minlength=len(io) - 1)
        mx, md, n = rel_change(s0, s1)
        res[m] = dict(cluster_sum_rel_change_max=mx, cluster_sum_rel_change_median=md, cluster_sums=n)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--chunk", required=True)
    ap.add_argument("--result", required=True)
    ap.add_argument("--procs", type=int, default=16)
    a = ap.parse_args()
    if os.path.lexists(a.result):
        sys.exit("result exists: %s" % a.result)

    def file_of(table):
        m = [f for f in glob.glob(os.path.join(a.src, table, "*.parquet")) if os.path.basename(f).split(".")[-2] == a.chunk]
        if len(m) != 1:
            sys.exit("no single %s file for %s" % (table, a.chunk))
        return m[0]
    jobs, events = [], {}
    for table, cols in COLUMNS.items():
        f = file_of(table)
        events[table] = pq.ParquetFile(f).metadata.num_rows
        jobs += [(f, c, events[table]) for c in cols]
    with ProcessPoolExecutor(a.procs) as ex:
        res = list(ex.map(one, jobs))
    out = {"chunk": a.chunk, "events": events, "columns": {}, "clusters": cluster_effect(file_of("reco/calo_cells"), file_of("reco/calo_clusters"))}
    for path, col, r in res:
        out["columns"][os.path.basename(os.path.dirname(path)) + "/" + col] = r
    json.dump(out, open(a.result, "x"), indent=1, default=str)
    print("precision, chunk %s: MB per event saved against 23 bits (largest relative error)" % a.chunk)
    for k, r in out["columns"].items():
        print("  %-32s base %.4f; %s" % (k, r["base_mb_per_event"], "; ".join(
            "%d bits %.4f (%.1e)" % (m, r[m]["saved_mb_per_event"], r[m]["max_rel_error"]) for m in BITS)))
    cl = out["clusters"]
    print("  cluster energy sums (%d clusters, %d of %d cells found): %s" % (cl["clusters"], cl["found"], cl["references"], "; ".join(
        "%d bits max %s median %s" % (m, cl[m]["cluster_sum_rel_change_max"], cl[m]["cluster_sum_rel_change_median"]) for m in BITS)))


if __name__ == "__main__":
    sys.exit(main())
