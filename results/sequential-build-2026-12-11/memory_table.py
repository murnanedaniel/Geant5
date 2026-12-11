"""Private and shared memory per process at the sample with the largest private memory, from the memory_*.json.gz of bench/memory_map.py.

  python3 memory_table.py <directory>
"""
import glob
import gzip
import json
import os
import sys


def processes(path, sample):
    """the simulation processes of a sample, and for a pool with a fork the parents"""
    if "fork" not in path:
        return sample["workers"], []
    by = {}
    for w in sample["workers"]:
        by.setdefault(w["tag"], []).append(w)
    pairs = [sorted(v, key=lambda w: w["pid"]) for v in by.values() if len(v) == 2]
    return [p[1] for p in pairs], [p[0] for p in pairs]


print("| pool | processes | private, mean | private, largest | shared after the fork | files | parent, private |\n|---|---|---|---|---|---|---|")
for path in sorted(glob.glob(os.path.join(sys.argv[1], "memory_*.json.gz"))):
    d = json.load(gzip.open(path))
    n = max(len(s["workers"]) for s in d["samples"])
    full = [s for s in d["samples"] if len(processes(path, s)[0]) == (n // 2 if "fork" in path else n)]
    s = max(full, key=lambda s: max(w["private_dirty"] for w in processes(path, s)[0]))
    kids, parents = processes(path, s)
    mean = lambda ws, k: sum(w[k] for w in ws) / len(ws) / 1024
    print("| %s | %d | %.2f | %.2f | %.2f | %.2f | %s |" % (os.path.basename(path)[7:-8], len(kids), mean(kids, "private_dirty"), max(w["private_dirty"] for w in kids) / 1024,
                                                     mean(kids, "shared_dirty"), mean(kids, "shared_clean"), "%.2f" % mean(parents, "private_dirty") if parents else ""))
