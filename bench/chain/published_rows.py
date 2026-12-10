#!/usr/bin/env python3
"""Do the published files hold every event?   published_rows.py <parquet dir> --events N   (in the pinned image)

The published tables have one row per event. Ends with 1 if a table doesn't hold N rows with N different event numbers.
"""
import argparse
import glob
import os
import sys

import pyarrow.compute as pc
import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("--events", type=int, required=True)
a = ap.parse_args()
bad, dirs = 0, sorted({os.path.dirname(p) for p in glob.glob(os.path.join(a.base, "**", "*.parquet"), recursive=True)})
for d in dirs:
    files = sorted(glob.glob(os.path.join(d, "*.parquet")))
    ids = [pq.read_table(f, columns=["event_id"])["event_id"] for f in files]
    rows, seen = sum(len(i) for i in ids), len(set().union(*(pc.unique(i).to_pylist() for i in ids)))
    ok = rows == a.events and seen == a.events
    bad += not ok
    print("%s: %d files, %d rows, %d events%s" % (os.path.relpath(d, a.base), len(files), rows, seen, "" if ok else "  WRONG"))
sys.exit(1 if bad or not dirs else 0)
