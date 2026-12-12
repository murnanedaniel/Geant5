#!/usr/bin/env python3
"""Sums the counter files of shadow_patch.py over all runs.   shadow_analyse.py <runs dir> <out.json>"""
import collections, glob, json, os, re, sys, tarfile
runs, outp = sys.argv[1], sys.argv[2]
cols = ["calls", "repeats", "result_differs", "split_differs", "g_differs", "nfks_differs", "g_differs_result_same",
        "cpu_s", "cpu_repeat_s"]
agg = collections.defaultdict(lambda: collections.Counter())
nfiles = 0
for tgz in sorted(glob.glob(os.path.join(runs, "run_*", "channel_logs.tgz"))):
    with tarfile.open(tgz) as tf:
        for m in tf.getmembers():
            if not re.search(r"g5bsfs_\d+_log\.txt$", m.name):
                continue
            nfiles += 1
            d = os.path.normpath(m.name).split(os.sep)[1]
            text = tf.extractfile(m).read().decode().strip().split("\n")
            agg[d]["process_cpu_s"] += float(text[0].split()[-1])
            for l in text[1:]:
                v = [float(x) for x in l.split()]
                for c, x in zip(cols, v[1:]):
                    agg[d][c] += x
tot = collections.Counter()
for d in agg.values():
    tot.update(d)
json.dump({"files": nfiles, "total": dict(tot), "dirs": {k: dict(v) for k, v in agg.items()}}, open(outp, "w"), indent=1)
print("counter files", nfiles)
print("all", dict(tot))
for d, v in sorted(agg.items(), key=lambda x: -x[1]["calls"])[:6]:
    print(d, dict(v))
