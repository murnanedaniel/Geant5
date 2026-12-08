#!/usr/bin/env python3
"""Content fingerprints of the outputs of the chain, for bit-identity checks between layouts.

    fingerprint.py make <run or chunk dir>... --root <base> -o fp.json.gz [--workers N]
    fingerprint.py compare <reference fp> <candidate fp> [--only <glob>] [--json out.json]

Multithreaded stages write events in completion order, and Pandora slices a run by entry ranges, so two
correct runs of the same layout differ in entry order. The fingerprint is therefore taken in event order:
  ROOT trees   every branch uproot can read, entries sorted (stable) by the event number
               (EventHeader.eventNumber for podio files; event_nr / event_id / eventNumber for ACTS trees),
               SHA-256 of the packed awkward buffers. A tree without an event number is hashed in file order.
  parquet      every column, rows sorted (stable) by event_id when the table has one, SHA-256 of the Arrow
               IPC bytes of the column; the file's own SHA-256 is kept as well.
  csv          lines sorted, SHA-256.
Timing, logs, JSON records and work directories are left out (they hold times and paths).
Runs in the pinned image (uproot, awkward, pyarrow).
"""
import argparse
import fnmatch
import gzip
import hashlib
import io
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

SKIP_DIRS = {"pandora_work", "logs", "units", "provenance", ".attempts", "configs"}
SKIP_FILES = {"timing.csv"}
KEYS = ["EventHeader/EventHeader.eventNumber", "EventHeader.eventNumber", "event_nr", "event_id", "eventNumber"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 24), b""):
            h.update(blk)
    return h.hexdigest()


def root_order(t):
    """Stable entry order by event number, or None; with the key name and the digest of the sorted keys."""
    import awkward as ak
    import numpy as np
    for k in KEYS:
        if k in t.keys():
            try:
                key = t[k].array(library="ak")
                if key.ndim > 1:
                    key = ak.firsts(key)
                key = ak.to_numpy(ak.fill_none(key, -1)).astype(np.int64)
                return np.argsort(key, kind="stable"), k, sha(np.sort(key).tobytes()), None
            except Exception as e:  # noqa: BLE001
                return None, k, None, "%s: %s" % (k, e)
    return None, None, None, None


def root_plan(path, group=12):
    """Split a ROOT file into (tree, branches) tasks of at most `group` branches, so that one large file is read by
    several workers."""
    import uproot
    tasks = []
    with uproot.open(path) as f:
        trees = sorted(set(k.split(";")[0] for k, c in f.classnames().items() if c == "TTree"))
        for tname in trees:
            t = f[tname]
            names = [b for b in t.keys(recursive=True) if not (len(t[b].branches) > 0 and t[b].interpretation is None)]
            if not names:
                tasks.append((tname, []))
            for i in range(0, len(names), group):
                tasks.append((tname, names[i:i + group]))
    return tasks


def fp_root_part(path, tname, names):
    import awkward as ak
    import numpy as np
    import uproot
    with uproot.open(path) as f:
        t = f[tname]
        order, okey, ksha, kerr = root_order(t)
        info = {"entries": int(t.num_entries), "branches": {}, "unreadable": []}
        if okey:
            info["order_key"] = okey
        if ksha:
            info["key_sha"] = ksha
        if kerr:
            info["key_error"] = kerr
        for b in names:
            try:
                arr = t[b].array(library="ak")
            except Exception:  # noqa: BLE001
                info["unreadable"].append(b)
                continue
            if order is not None and len(arr) == len(order):
                arr = arr[order]
            arr = ak.to_packed(arr)
            form, length, bufs = ak.to_buffers(arr)
            h = hashlib.sha256()
            h.update(form.to_json().encode())
            h.update(str(length).encode())
            for name in sorted(bufs):
                h.update(name.encode())
                h.update(np.ascontiguousarray(bufs[name]).tobytes())
            info["branches"][b] = h.hexdigest()
    return info


def fp_parquet(path):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    t = pq.read_table(path)
    out = {"kind": "parquet", "rows": t.num_rows, "file_sha": file_sha(path), "schema": sha(str(t.schema).encode()),
           "columns": {}}
    if "event_id" in t.column_names and t.num_rows:
        idx = pc.sort_indices(t, sort_keys=[("event_id", "ascending")])
        t = t.take(idx)
        out["sorted_by"] = "event_id"
    for name in t.column_names:
        col = t.column(name).combine_chunks()
        sink = io.BytesIO()
        tbl = pa.table({name: col})
        with pa.ipc.new_stream(sink, tbl.schema) as w:
            w.write_table(tbl)
        out["columns"][name] = sha(sink.getvalue())
    return out


def fp_csv(path):
    with open(path, "rb") as f:
        lines = f.read().splitlines()
    head, body = (lines[:1], lines[1:]) if lines else ([], [])
    return {"kind": "csv", "lines": len(lines), "sha_sorted": sha(b"\n".join(head + sorted(body)))}


def one(args):
    path, rel = args[0], args[1]
    try:
        if path.endswith(".root"):
            return rel, ("part", args[2], fp_root_part(path, args[2], args[3]))
        if path.endswith(".parquet"):
            return rel, fp_parquet(path)
        if path.endswith(".csv"):
            return rel, fp_csv(path)
    except Exception as e:  # noqa: BLE001
        return rel, {"kind": "error", "error": repr(e)}
    return rel, None


def cmd_make(a):
    jobs = []
    for d in a.dirs:
        if os.path.isfile(d):
            jobs.append((d, os.path.relpath(d, a.root)))
            continue
        for root, dirs, files in os.walk(d, followlinks=False):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for fn in files:
                p = os.path.join(root, fn)
                if fn in SKIP_FILES or os.path.islink(p) or not fn.endswith((".root", ".parquet", ".csv")):
                    continue
                jobs.append((p, os.path.relpath(p, a.root)))
    res = {}
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        roots = [j for j in jobs if j[0].endswith(".root")]
        plans = dict(zip([j[0] for j in roots], ex.map(root_plan, [j[0] for j in roots])))
        tasks = [j for j in jobs if not j[0].endswith(".root")]
        for p, rel in roots:
            res[rel] = {"kind": "root", "trees": {}}
            tasks += [(p, rel, tname, names) for tname, names in plans[p]]
        tasks.sort(key=lambda j: -os.path.getsize(j[0]))
        for rel, fp in ex.map(one, tasks):
            if fp is None:
                continue
            if isinstance(fp, tuple) and fp[0] == "part":
                tinfo = res[rel]["trees"].setdefault(fp[1], {"entries": fp[2]["entries"], "branches": {},
                                                             "unreadable": []})
                for k in ("order_key", "key_sha", "key_error"):
                    if k in fp[2]:
                        tinfo[k] = fp[2][k]
                tinfo["branches"].update(fp[2]["branches"])
                tinfo["unreadable"] += fp[2]["unreadable"]
            else:
                res[rel] = fp
    with gzip.open(a.o, "wt") as f:
        json.dump({"root": os.path.abspath(a.root), "files": res}, f, sort_keys=True)
    errs = [k for k, v in res.items() if v.get("kind") == "error"]
    unread = sum(len(t["unreadable"]) for v in res.values() if v.get("kind") == "root" for t in v["trees"].values())
    print("fingerprinted %d files, %d errors, %d unreadable branches -> %s" % (len(res), len(errs), unread, a.o))
    for k in errs[:10]:
        print("  error", k, res[k]["error"])


def load(p):
    with gzip.open(p, "rt") as f:
        return json.load(f)["files"]


def items(fp):
    """Flatten a file fingerprint to {item: digest} for comparison (file-level byte hashes left out)."""
    k = fp.get("kind")
    if k == "root":
        d = {}
        for t, info in fp["trees"].items():
            d["%s:entries" % t] = info["entries"]
            for b, h in info["branches"].items():
                d["%s:%s" % (t, b)] = h
            for b in info["unreadable"]:
                d["%s:%s" % (t, b)] = "unreadable"
        return d
    if k == "parquet":
        d = {"rows": fp["rows"], "schema": fp["schema"]}
        d.update({"col:" + c: h for c, h in fp["columns"].items()})
        return d
    if k == "csv":
        return {"lines": fp["lines"], "sha_sorted": fp["sha_sorted"]}
    return {"error": fp.get("error")}


def cmd_compare(a):
    r, c = load(a.reference), load(a.candidate)
    if a.only:
        r = {k: v for k, v in r.items() if any(fnmatch.fnmatch(k, g) for g in a.only)}
        c = {k: v for k, v in c.items() if any(fnmatch.fnmatch(k, g) for g in a.only)}
    rep = {"reference": a.reference, "candidate": a.candidate, "only": a.only,
           "missing_in_candidate": sorted(set(r) - set(c)), "extra_in_candidate": sorted(set(c) - set(r)),
           "files_compared": 0, "files_identical": 0, "items_compared": 0, "differences": [],
           "unreadable_items": 0, "parquet_files_byte_identical": 0, "parquet_files": 0}
    for f in sorted(set(r) & set(c)):
        ri, ci = items(r[f]), items(c[f])
        rep["files_compared"] += 1
        diff = [k for k in sorted(set(ri) | set(ci)) if ri.get(k) != ci.get(k)]
        rep["items_compared"] += len(ri)
        rep["unreadable_items"] += sum(1 for v in ri.values() if v == "unreadable")
        if r[f].get("kind") == "parquet":
            rep["parquet_files"] += 1
            rep["parquet_files_byte_identical"] += int(r[f]["file_sha"] == c[f].get("file_sha"))
        if diff:
            rep["differences"].append({"file": f, "items": diff[:20], "n_items": len(diff)})
        else:
            rep["files_identical"] += 1
    rep["identical"] = (not rep["differences"] and not rep["missing_in_candidate"]
                        and not rep["extra_in_candidate"] and rep["files_compared"] > 0)
    s = ("identical" if rep["identical"] else "DIFFERENT") + ": %d of %d files, %d items, %d unreadable; " \
        "parquet byte-identical %d of %d; missing %d, extra %d" % (
            rep["files_identical"], rep["files_compared"], rep["items_compared"], rep["unreadable_items"],
            rep["parquet_files_byte_identical"], rep["parquet_files"], len(rep["missing_in_candidate"]),
            len(rep["extra_in_candidate"]))
    rep["summary"] = s
    print(s)
    for d in rep["differences"][:10]:
        print("  ", d["file"], d["n_items"], d["items"][:5])
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1)
    return 0 if rep["identical"] else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("make")
    p.add_argument("dirs", nargs="+")
    p.add_argument("--root", required=True, help="paths in the fingerprint are relative to this")
    p.add_argument("-o", required=True)
    p.add_argument("--workers", type=int, default=32)
    p = sub.add_parser("compare")
    p.add_argument("reference")
    p.add_argument("candidate")
    p.add_argument("--only", action="append", default=None, help="glob over relative paths")
    p.add_argument("--json", default=None)
    a = ap.parse_args()
    if a.cmd == "make":
        cmd_make(a)
        return 0
    if a.cmd == "compare":
        return cmd_compare(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
