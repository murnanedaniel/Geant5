#!/usr/bin/env python3
"""Runs with a completed and with a failed shower per pack, and the downloads of the PDF set of the shower, from the time-stamped mg.log.

    gen_pdf_downloads.py <dir with jobs> [...]      every <dir>/<job>/<pack>/run_*/mg.log, also one level deeper

A pack with overlapping downloads had a second installation of the set start before the first ended.
"""
import collections, glob, re, sys
P = collections.defaultdict(list); good = collections.Counter(); bad = collections.Counter(); damaged = 0
for root in sys.argv[1:]:
    root = root.rstrip("/") + "/"
    for f in sorted(glob.glob(root + "*/*/run_*/mg.log") + glob.glob(root + "*/*/*/run_*/mg.log")):
        pack = f[len(root):].rsplit("/run_", 1)[0]; run = int(re.search(r"run_(\d+)/mg.log$", f)[1]); a = b = None
        for l in open(f, errors="replace"):
            if "Trying to download NNPDF" in l: a = float(l.split()[0])
            elif "successfully downloaded" in l: b = float(l.split()[0])
            elif "Unable to" in l: damaged += 1
            elif "Run complete" in l: good[pack] += 1
            elif "No file has been generated" in l: bad[pack] += 1
        if a: P[pack].append((a, b or float("inf"), run))
over = []
for p in sorted(set(good) | set(bad) | set(P)):
    d = sorted(P[p]); o = any(y[0] < max(x[1] for x in d[:i + 1]) for i, (x, y) in enumerate(zip(d, d[1:])))
    if o: over.append(p)
    print("%-42s complete %3d  failed %2d  downloads %d%s  %s" % (p, good[p], bad[p], len(d), " overlapping" if o else "",
          ", ".join("run %d %.1f to %.1f s" % (r, a - d[0][0], b - d[0][0]) for a, b, r in d)))
n = set(good) | set(bad)
print("\n%d packs, %d runs complete, %d runs failed in %d packs; overlapping downloads in %d packs, of which %d failed; lines with 'Unable to' %d"
      % (len(n), sum(good.values()), sum(bad.values()), len(bad), len(over), sum(p in bad for p in over), damaged))
