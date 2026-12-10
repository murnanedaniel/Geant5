#!/usr/bin/env python3
"""Compare the parton-level events of packed generation runs of two builds, record by record.

    gen_identical.py <out.json> <node dir a>:<node dir b> [...] --seeds <seed of run 0> [...] [--summaries <dir a>:<dir b> ...]

    --seeds <s> ...    one per pair, the seed of the plan: run k must have seed s + k in both
    --runs <n>         runs 0 to n-1 must be in both node dirs (default 16)
    --extra-b <n>      node dir b also holds runs up to n + extra - 1 (a layout with more runs), which have no counterpart
    --events <n>       parton events expected in every run (default 17500)

A node dir is the out dir of one gen_node.sh call with run_<k>/events.lhe.gz (plan line #keep_lhe). Compared for every run: the seed, the number of records, every <event> record in order as printed (optional weights
included), and the <init> block with the cross-sections. With --summaries (one pair per node pair, in the same order) also
the event summaries after shower and merging (gen_event_summary.py), all columns in row order, at 1e-4 * |a| + 1e-9; the event
numbers must be equal. The result file is written in any case, unreadable files included. The exit code is 1 when a run is missing or anything differs.
"""
import argparse, glob, gzip, json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("pairs", nargs="+"); ap.add_argument("--summaries", nargs="+", default=[]); ap.add_argument("--extra-b", type=int, default=0); ap.add_argument("--runs", type=int, default=16); ap.add_argument("--seeds", type=int, nargs="+", required=True); ap.add_argument("--events", type=int, default=17500)
a = ap.parse_args()
if min(a.runs, a.events) < 1 or a.extra_b < 0: ap.error("runs and events must be positive")
COLUMNS = """run event w w_stable w_central w_central_sumpt w_pt_1_2 w_pt_2_5 w_pt_5_10 w_pt_10_20 w_pt_20_50 w_pt_50_inf
w_eta_0_0.5 w_eta_0.5_1 w_eta_1_1.5 w_eta_1.5_2.5 w_eta_2.5_4 w_eta_4_inf""".split()   # gen_event_summary.py

def read(p):
    s = gzip.open(p, "rt").read()
    ev = re.findall(r"<event\b.*?</event>", s, re.S)
    if not len(ev) == len(re.findall(r"<event\b", s)) == s.count("</event>") or not s.rstrip().endswith("</LesHouchesEvents>"): raise ValueError("broken LHE file " + p)
    return ev, re.findall(r"<init>.*?</init>", s, re.S)

def one(t):
    try: return compare(*t)
    except Exception as e: return {"a": os.path.basename(t[0]), "b": os.path.basename(t[1]), "run": t[2], "error": repr(e)}

def compare(da, db, k, sa, sb, seed):
    R = [json.load(open("%s/run_%d/run.json" % (d, k))) for d in (da, db)]
    (x, ix), (y, iy) = read("%s/run_%d/events.lhe.gz" % (da, k)), read("%s/run_%d/events.lhe.gz" % (db, k))
    r = {"a": os.path.basename(da), "b": os.path.basename(db), "run": k, "events_a": len(x), "events_b": len(y),
         "identical": sum(p == q for p, q in zip(x, y)), "init_identical": len(ix) == 1 and ix == iy,
         "seed_equal": all(int(x["seed"]) == seed + k for x in R)}
    if sa:
        import numpy as np, pandas as pd
        p, q = (pd.read_parquet("%s/run_%d.parquet" % (d, k)) for d in (sa, sb))
        c = [n for n in p if n != "run"]   # the run number differs between packs by construction
        ok = len(p) == len(q) == R[0]["events_out"] == R[1]["events_out"] > 0 and list(p) == list(q) == COLUMNS and p["event"].dtype.kind == q["event"].dtype.kind == "i" and bool((p["event"].to_numpy() == q["event"].to_numpy()).all())
        if ok: x, y = p[c].to_numpy(float), q[c].to_numpy(float); ok = bool(np.isfinite(x).all() and np.isfinite(y).all() and (abs(x - y) <= 1e-4 * abs(x) + 1e-9).all())
        r.update(merged_a=len(p), merged_b=len(q), merged_columns=len(c), merged_equal=ok)
    return r

if __name__ == "__main__":
    if os.path.exists(a.out): os.remove(a.out)
    if not all(d for x in a.pairs + a.summaries for d in (x.split(":") if x.count(":") == 1 else [""])): sys.exit("every pair is <dir a>:<dir b>")
    if len(a.seeds) != len(a.pairs): sys.exit("one seed per pair of node dirs")
    jobs, missing = [], []
    if a.summaries and len(a.summaries) != len(a.pairs): sys.exit("one pair of summaries per pair of node dirs")
    for i, pair in enumerate(a.pairs):
        da, db = (d.rstrip("/") for d in pair.split(":")); sa, sb = a.summaries[i].split(":") if a.summaries else (None, None)
        runs = [{int(os.path.basename(os.path.dirname(f))[4:]) for f in glob.glob(d + "/run_*/events.lhe.gz")} for d in (da, db)]
        if runs[0] != set(range(a.runs)) or runs[1] != set(range(a.runs + a.extra_b)): missing.append("%s: %d runs in a, %d in b, %d common" % (pair, len(runs[0]), len(runs[1]), len(runs[0] & runs[1])))
        jobs += [(da, db, k, sa, sb, a.seeds[i]) for k in sorted(runs[0] & runs[1])]
    with ProcessPoolExecutor(16) as ex: rows = list(ex.map(one, jobs))
    tot = {}
    for r in rows:
        t = tot.setdefault(r["a"] + " / " + r["b"], {"runs": 0, "events_a": 0, "events_b": 0, "identical": 0, "init_identical": 0, "seed_equal": 0, "merged_a": 0, "merged_b": 0, "merged_equal": 0})
        t["runs"] += 1
        for n in list(t)[1:]: t[n] += int(r.get(n, 0))
    bad = ["%s / %s run %d" % (r["a"], r["b"], r["run"]) for r in rows if "error" in r or not (r["events_a"] == r["events_b"] == r["identical"] == a.events and r["init_identical"] and r["seed_equal"] and r.get("merged_equal", True))]
    json.dump({"total": tot, "missing": missing, "different": bad, "runs": rows}, open(a.out, "w"), indent=1)
    print(json.dumps(tot, indent=1))
    if missing or bad: sys.exit("NOT IDENTICAL: %s" % "; ".join(missing + bad))
    print("identical")
