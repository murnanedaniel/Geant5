#!/usr/bin/env python3
"""Compare the parton-level events of packed generation runs of two builds, record by record.

    gen_identical.py <out.json> <node dir a>:<node dir b> [...] [--summaries <dir a>:<dir b> ...]

A node dir is the out dir of one gen_node.sh call with run_<k>/events.lhe.gz (plan line #keep_lhe). Compared for every run that
both directories hold: the number of records, every <event> record in order as printed (optional weights
included), and the <init> block with the cross-sections. With --summaries (one pair per node pair, in the same order) also
the event summaries after shower and merging (gen_event_summary.py), at a relative 1e-4.
"""
import argparse, glob, gzip, json, os, re
from concurrent.futures import ProcessPoolExecutor
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("pairs", nargs="+"); ap.add_argument("--summaries", nargs="*", default=[])
a = ap.parse_args()

def read(p):
    s = gzip.open(p, "rt").read()
    return re.findall(r"<event[ >].*?</event>", s, re.S), re.findall(r"<init>.*?</init>", s, re.S)

def one(t):
    da, db, k, sa, sb = t
    (x, ix), (y, iy) = read("%s/run_%d/events.lhe.gz" % (da, k)), read("%s/run_%d/events.lhe.gz" % (db, k))
    r = {"a": os.path.basename(da), "b": os.path.basename(db), "run": k, "events_a": len(x), "events_b": len(y),
         "identical": sum(p == q for p, q in zip(x, y)), "init_identical": bool(ix) and ix == iy}
    if sa:
        import pandas as pd
        p, q = (pd.read_parquet("%s/run_%d.parquet" % (d, k)) for d in (sa, sb))
        c = [n for n in p if "run" not in n]
        r.update(merged_a=len(p), merged_b=len(q), merged_equal=len(p) == len(q) and bool(((p[c] - q[c]).abs() <= 1e-4 * p[c].abs() + 1e-9).all().all()))
    return r

if __name__ == "__main__":
    jobs = []
    for i, pair in enumerate(a.pairs):
        da, db = (d.rstrip("/") for d in pair.split(":")); sa, sb = a.summaries[i].split(":") if a.summaries else (None, None)
        runs = [{int(os.path.basename(os.path.dirname(f))[4:]) for f in glob.glob(d + "/run_*/events.lhe.gz")} for d in (da, db)]
        if not runs[0] & runs[1]: raise SystemExit("no common runs in " + pair)
        jobs += [(da, db, k, sa, sb) for k in sorted(runs[0] & runs[1])]
    with ProcessPoolExecutor(16) as ex: rows = list(ex.map(one, jobs))
    tot = {}
    for r in rows:
        t = tot.setdefault(r["a"] + " / " + r["b"], {"runs": 0, "events_a": 0, "events_b": 0, "identical": 0, "init_identical": 0, "merged_a": 0, "merged_b": 0, "merged_equal": 0})
        t["runs"] += 1
        for n in list(t)[1:]: t[n] += int(r.get(n, 0))
    json.dump({"total": tot, "runs": rows}, open(a.out, "w"), indent=1)
    print(json.dumps(tot, indent=1))
