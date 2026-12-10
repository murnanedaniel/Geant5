#!/usr/bin/env python3
"""Do all published tables hold the same N events?   published_rows.py <parquet dir> --events N   (in the pinned image)

The published tables have one row per event. Ends with 1 if one of the ten tables is missing, doesn't hold N rows with the event
numbers 0 to N-1, each once, or if there is a table that isn't expected.
"""
import argparse
import glob
import os
import sys

import numpy as np
import pyarrow.parquet as pq

TABLES = {"reco/" + t for t in ("calo_cells", "calo_clusters", "pfos", "tracker_hits", "tracks", "truth_tracks", "vertices")} \
    | {"truth/" + t for t in ("generator_particles", "particles", "tracker_simhits")}

ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("--events", type=int, required=True)
a = ap.parse_args()
found = {os.path.relpath(os.path.dirname(p), a.base) for p in glob.glob(os.path.join(a.base, "**", "*.parquet"), recursive=True)}
bad = 0
for t in sorted(TABLES | found):
    files = sorted(glob.glob(os.path.join(a.base, t, "*.parquet")))
    cols = [pq.read_table(f, columns=["event_id"])["event_id"] for f in files]
    nulls = sum(c.null_count for c in cols)
    ids = np.sort(np.concatenate([c.to_numpy() for c in cols])) if files and not nulls else np.array([])
    ok = t in TABLES and len(ids) == a.events and np.array_equal(ids, np.arange(a.events))
    bad += not ok
    print("%s: %d files, %d rows, event numbers %s" % (t, len(files), sum(len(c) for c in cols), "0 to %d, each once" % (a.events - 1) if ok else "WRONG"))
sys.exit(1 if bad else 0)
