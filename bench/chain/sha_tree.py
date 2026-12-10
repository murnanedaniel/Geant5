#!/usr/bin/env python3
"""Checksums of the Parquet files below a directory, and their comparison with a reference list.

    sha_tree.py make <dir> -o <list> [--only name,name]       sha256 and path relative to <dir>, sorted by path
    sha_tree.py compare <reference list> <list> --expect N    0 only if the list holds N files and each has its reference's checksum

--only keeps files whose directory has one of these names. Python 3.6, no packages.
"""
import argparse
import hashlib
import os
import sys
from concurrent.futures import ThreadPoolExecutor


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb", buffering=0) as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def read(p):
    with open(p) as f:
        return {os.path.normpath(x.split(None, 1)[1].strip()): x.split()[0] for x in f}


ap = argparse.ArgumentParser()
ap.add_argument("what", choices=["make", "compare"])
ap.add_argument("a")
ap.add_argument("b", nargs="?")
ap.add_argument("-o")
ap.add_argument("--only", default="")
ap.add_argument("--expect", type=int)
a = ap.parse_args()
if a.what == "make":
    only = set(x for x in a.only.split(",") if x)
    files = sorted(os.path.relpath(os.path.join(d, f), a.a) for d, _, fs in os.walk(a.a) for f in fs
                   if f.endswith(".parquet") and (not only or os.path.basename(d) in only))
    with ThreadPoolExecutor(48) as ex, open(a.o, "w") as out:
        for f, h in zip(files, ex.map(sha, [os.path.join(a.a, f) for f in files])):
            out.write("%s  %s\n" % (h, f))
    print("%d files" % len(files))
else:
    ref, new = read(a.a), read(a.b)
    bad = [k for k in sorted(new) if ref.get(k) != new[k]]
    print("%d of %d files identical to the reference, %d expected%s" % (len(new) - len(bad), len(new), a.expect,
                                                                   "; first differences %s" % bad[:4] if bad else ""))
    sys.exit(bool(bad) or len(new) != a.expect)
