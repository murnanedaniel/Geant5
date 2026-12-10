#!/usr/bin/env python3
"""Fold `perf script` output of a packed node into counts per call stack, on the node, so that the large files stay there.

  perf script -i perf.data --symfs SYMFS --ns --no-inline -F tid,time,ip,sym,dso | python3 fold_stacks.py \\
      --plugin-json 'POOL/w*/bench.json' [--tags DIR] --out stacks.tsv.gz

The samples are cut to the time in which the event loop of every worker runs: from the latest start to the earliest end.
One row per distinct (particle, subdetector, stack): count, particle, subdetector, stack from the event loop to the
leaf. A frame is <function>@<library> without arguments and without the suffixes of GCC's clones. Frames above
G4EventManager or G4WorkerRunManager are cut; a stack that reaches neither starts with [cut].
"""
import argparse
import bisect
import collections
import glob
import gzip
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calltree  # noqa: E402

CLONE = re.compile(r"\.(lto_priv|part|constprop|isra|cold|localalias)(\.\d+)?")
ROOT = re.compile(r"^G4(Worker|MT|Task|WorkerTask)?RunManager::(DoEventLoop|DoWork|ProcessOneEvent)$|^G4EventManager::ProcessOneEvent$")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin-json", required=True)
    ap.add_argument("--tags", default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    loops = [json.load(open(p)) for p in glob.glob(a.plugin_json)]
    lo = int(1e9 * max(d["first_begin_monotonic_s"] for d in loops))
    hi = int(1e9 * min(d["last_end_monotonic_s"] for d in loops))
    logs, pnames, vnames = calltree.load_tags(a.tags) if a.tags else ({}, {}, {})
    cache, counts = {}, collections.Counter()
    read = used = cut = 0

    def context(tid, t):
        if tid not in logs:
            return "-", "-"
        pid, ts, keys = logs[tid]
        i = bisect.bisect_right(ts, t) - 1
        k = keys[i] & 0xffffffff if i >= 0 else 0xffffffff
        if k == 0xffffffff:
            return "no track", "no track"
        return (calltree.particle_class(pnames.get((pid, k >> 16), "unknown")),
                calltree.costmap.subdetector(vnames.get((pid, k & 0xffff), "none")))

    for tid, t, frames in calltree.parse_perf_script(sys.stdin):
        read += 1
        if not lo <= t <= hi or not frames:
            continue
        used += 1
        names = []
        for key in frames:
            v = cache.get(key)
            if v is None:
                sym, dso = key
                dso = calltree.short_dso(dso)
                fn = "[unknown]" if sym == "[unknown]" else CLONE.sub("", calltree.strip_args(sym))
                v = cache[key] = (fn, (fn + "@" + dso).replace("\t", " ").replace(";", ","))
            names.append(v)
        root = next((i for i, (f, _) in enumerate(names) if ROOT.match(f)), None)   # innermost frame first
        stack = [v for _, v in (names if root is None else names[:root])][::-1]
        if root is None:
            cut += 1
            stack.insert(0, "[cut]")
        counts[context(tid, t) + (";".join(stack),)] += 1
    with gzip.open(a.out, "wt") as f:
        f.write("# read=%d used=%d cut=%d window_s=%.3f workers=%d\n" % (read, used, cut, (hi - lo) * 1e-9, len(loops)))
        for (p, s, st), n in counts.most_common():
            f.write("%d\t%s\t%s\t%s\n" % (n, p, s, st))
    print("%s: read %d, in the window %d, without a root frame %d" % (os.path.basename(a.out), read, used, cut))


if __name__ == "__main__":
    main()
