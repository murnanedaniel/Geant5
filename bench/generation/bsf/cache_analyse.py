#!/usr/bin/env python3
"""Sums the counter files of cache_patch.py (shadow mode) over all runs.   cache_analyse.py <runs dir> <out.json>"""
import collections, glob, json, os, re, sys, tarfile
runs, outp = sys.argv[1], sys.argv[2]
tot = collections.Counter()
dirs = collections.defaultdict(collections.Counter)
nfiles = 0
for tgz in sorted(glob.glob(os.path.join(runs, "run_*", "channel_logs.tgz"))):
    with tarfile.open(tgz) as tf:
        for m in tf.getmembers():
            if not re.search(r"g5bsfc_\d+_log\.txt$", m.name):
                continue
            nfiles += 1
            d = os.path.normpath(m.name).split(os.sep)[1]
            text = tf.extractfile(m).read().decode().strip().split("\n")
            h = text[0].split()
            c = collections.Counter(cpu_s=float(h[2]), look_s=float(h[4]), skipped_s=float(h[6]))
            for l in text[1:]:
                k, n, hit, dif = [int(x) for x in l.split()]
                c["calls"] += n; c["hits"] += hit; c["differing"] += dif
            dirs[d].update(c); tot.update(c)
json.dump({"files": nfiles, "total": dict(tot), "dirs": {k: dict(v) for k, v in dirs.items()}}, open(outp, "w"), indent=1)
print("counter files", nfiles)
print("total", dict(tot))
print("saving share of the CPU of these processes: %.4f (skipped %.4f, cost of the cache %.4f)" % (
    (tot["skipped_s"] - tot["look_s"]) / tot["cpu_s"], tot["skipped_s"] / tot["cpu_s"], tot["look_s"] / tot["cpu_s"]))
