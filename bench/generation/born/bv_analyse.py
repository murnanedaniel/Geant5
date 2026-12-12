#!/usr/bin/env python3
"""Sums the counter files of the Born screen (g5bv_<pid>_log.txt) over the runs of a pack.   bv_analyse.py <pack dir> <out.json>"""
import collections, glob, json, os, re, sys, tarfile
tot = collections.Counter(); files = 0
for tgz in sorted(glob.glob(os.path.join(sys.argv[1], "run_*", "channel_logs.tgz"))):
    with tarfile.open(tgz) as tf:
        for m in tf.getmembers():
            if not re.search(r"g5bv_\d+_log\.txt$", m.name): continue
            files += 1
            t = tf.extractfile(m).read().decode().split()
            # G5BV mode M points P cpu_s C checked N differ D by output 5 ints vec NV TV scalar NS TS
            v = dict(points=int(t[4]), cpu_s=float(t[6]), checked=int(t[8]), differ=int(t[10]),
                     vec_points=int(t[19]), vec_s=float(t[20]), scalar_points=int(t[22]), scalar_s=float(t[23]))
            for k, x in enumerate(t[13:18]): v["differ_output_%d" % (k + 1)] = int(x)
            tot.update(v)
out = {"files": files, "total": dict(tot)}
if tot["vec_points"] and tot["scalar_points"]:
    out["ratio"] = (tot["scalar_s"] / tot["scalar_points"]) / (tot["vec_s"] / tot["vec_points"])
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(json.dumps(out))
