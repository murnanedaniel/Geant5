#!/usr/bin/env python3
"""Sums the counter files of cache_patch.py (shadow mode) over all runs.   cache_analyse.py <runs dir> <out.json>

g5bsfc_<pid>_log.txt: counters of one process at one moment (every 2000 calls of the wrapper, and after a differing hit).
In cshadow mode its header also carries the time of the column check of SAVEAMP at the same moment, so saving and cost
cover the same part of the process. g5savc_<pid>_log.txt (every 1000 checks): the check time of processes that wrote
no g5bsfc file is counted as cost with no saving; their CPU is not in cpu_s."""
import collections, glob, json, os, re, sys, tarfile
runs, outp = sys.argv[1], sys.argv[2]
tot = collections.Counter()
dirs = collections.defaultdict(collections.Counter)
nfiles = 0
chk_only = {}
seen = set()
for tgz in sorted(glob.glob(os.path.join(runs, "run_*", "channel_logs.tgz"))):
    with tarfile.open(tgz) as tf:
        for m in tf.getmembers():
            mm = re.search(r"(g5bsfc|g5savc)_(\d+)_log\.txt$", m.name)
            if not mm:
                continue
            key = (tgz, os.path.dirname(m.name), mm.group(2))
            h_all = tf.extractfile(m).read().decode().strip().split("\n")
            h = h_all[0].split()
            if mm.group(1) == "g5savc":
                chk_only[key] = (float(h[2]), int(h[4]))
                continue
            seen.add(key)
            nfiles += 1
            d = os.path.normpath(m.name).split(os.sep)[1]
            c = collections.Counter(cpu_s=float(h[2]), look_s=float(h[4]), skipped_s=float(h[6]))
            if len(h) >= 12:
                c["chk_s"] += float(h[10]); c["checks"] += int(h[12])
            for l in h_all[1:]:
                k, n, hit, dif = [int(x) for x in l.split()]
                c["calls"] += n; c["hits"] += hit; c["differing"] += dif
            dirs[d].update(c); tot.update(c)
extra = [v for k, v in chk_only.items() if k not in seen]
tot["chk_s_no_counter_file"] = sum(v[0] for v in extra)
json.dump({"files": nfiles, "processes_with_checks_only": len(extra), "total": dict(tot),
           "dirs": {k: dict(v) for k, v in dirs.items()}}, open(outp, "w"), indent=1)
print("counter files", nfiles, "processes with only check files", len(extra))
print("total", dict(tot))
if tot["cpu_s"] > 0:
    cost = tot["look_s"] + tot["chk_s"] + tot["chk_s_no_counter_file"]
    print("net saving %.1f s; skipped %.1f s, cost of the cache %.1f s (column check %.1f s, of it %.1f s in processes "
          "without counter files); share of the CPU of the processes with counter files: %.4f" % (
              tot["skipped_s"] - cost, tot["skipped_s"], cost, tot["chk_s"] + tot["chk_s_no_counter_file"],
              tot["chk_s_no_counter_file"], (tot["skipped_s"] - cost) / tot["cpu_s"]))
