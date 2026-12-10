#!/usr/bin/env python3
"""Cost and first physics numbers of the EM settings screen (docs/benchmarks/em_settings.md).

  em_screen.py extract <pool dir> <out.csv>     one row per event from the Geant4 files of a pool (w*/edm4hep.root); needs uproot
  em_screen.py report <result dir> <reference> <arm> [<arm> ...] [--json out.json]
  em_screen.py physics <result dir> <reference> <arm> [<arm> ...] [--json out.json]     <result dir>/run_*/events_<arm>.csv, all runs together

The report reads, per arm, plugin_<arm>/w*.json (times), steps_<arm>/w*.json (step tables) and events_<arm>.csv. Pairs are formed by worker and
event number. Shifts are ratios of sums with the standard error of the paired difference. One-thread files hold every event twice (issue 5):
the first copy is used, and the two have to agree. The stop rule of the page is applied from 256 events.
"""
import argparse
import csv
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
CALO = ["ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap"]
TRACKER = ["PixelBarrel", "PixelEndcap", "ShortStripBarrel", "ShortStripEndcap", "LongStripBarrel", "LongStripEndcap"]


def extract_file(path):
    import awkward as ak
    import uproot
    t = uproot.open(path)["events"]
    number = ak.flatten(t["EventHeader/EventHeader.eventNumber"].array()).tolist()
    cols = {}
    for c in CALO:
        e = t["%sCollection/%sCollection.energy" % (c, c)].array()
        cols["e_" + c] = ak.sum(ak.values_astype(e, "float64"), axis=1).tolist()
        cols["n_" + c] = ak.num(e).tolist()
    hits = [ak.num(t["%sReadout/%sReadout.eDep" % (c, c)].array()).tolist() for c in TRACKER]
    cols["tracker_hits"] = [sum(v) for v in zip(*hits)]
    cols["particles"] = ak.num(t["MCParticles/MCParticles.PDG"].array()).tolist()
    rows = {}
    for i, n in enumerate(number):
        row = {k: v[i] for k, v in cols.items()}
        if n in rows and rows[n] != row:
            sys.exit("%s: the copies of event %d differ" % (path, n))
        rows.setdefault(n, row)
    return rows


def extract(pool, out):
    from concurrent.futures import ProcessPoolExecutor
    files = sorted(glob.glob(os.path.join(pool, "w*", "edm4hep.root")))
    with ProcessPoolExecutor(min(32, max(1, len(files)))) as ex, open(out, "w", newline="") as f:
        w = None
        for path, rows in zip(files, ex.map(extract_file, files)):
            for n in sorted(rows):
                row = {"worker": os.path.basename(os.path.dirname(path)), "event": n, **rows[n]}
                if w is None:
                    w = csv.DictWriter(f, fieldnames=list(row))
                    w.writeheader()
                w.writerow(row)
    if w is None:
        sys.exit("no events in " + pool)


def events(path):
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            v = {k: float(x) for k, x in r.items() if k not in ("worker", "event")}
            e = sum(v["e_" + c] for c in CALO)
            n = sum(v["n_" + c] for c in CALO)
            q = {"energy": (e, 1), **{"energy " + c: (v["e_" + c], 1) for c in CALO}, "cells": (n, 1), **{"cells " + c: (v["n_" + c], 1) for c in CALO},
                 "energy per cell": (e, n), "HCal share": (v["e_HCalBarrel"] + v["e_HCalEndcap"], e), "tracker hits": (v["tracker_hits"], 1),
                 "particles": (v["particles"], 1)}
            out[(r["worker"], int(r["event"]))] = q
    return out


def shift(ref, cand, q):
    """Relative shift in % of sum(a)/sum(b) and its standard error, from paired events."""
    keys = sorted(ref)
    s = [sum(side[k][q][i] for k in keys) for side in (ref, cand) for i in (0, 1)]
    r = [s[0] / s[1], s[2] / s[3]]
    n = len(keys)
    # Linear term of the ratio for each event; with a denominator of one it is the plain difference of sums.
    plain = all(ref[k][q][1] == 1 for k in keys[:2])
    d = []
    for k in keys:
        (a0, b0), (a1, b1) = ref[k][q], cand[k][q]
        x0, x1 = (a0 / s[0] * n, a1 / s[0] * n) if plain else (n * (a0 - r[0] * b0) / s[0], n * (a1 - r[1] * b1) / s[2])
        d.append(x1 - x0)
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n)
    return 100 * (r[1] / r[0] - 1), 100 * se


GROUPS = [("ECal", ("ECal",)), ("HCal", ("HCal",)), ("rest", ("",))]


def steps(directory):
    n, ev = {}, 0
    for p in sorted(glob.glob(os.path.join(directory, "w*.json"))):
        d = json.load(open(p))
        ev += len(d["events"])
        for reg, part, _, _, s, *_ in d["step_cells"]:
            name, pdg = d["regions"][reg], d["particles"][part]
            g = next(g for g, keys in GROUPS if any(k in name for k in keys))
            kind = "e" if pdg in ("e-", "e+") else "gamma" if pdg == "gamma" else "other"
            n[(g, kind)] = n.get((g, kind), 0) + s
    return {k: v / ev for k, v in n.items()}, ev


def report(res, ref, arms):
    from paired_timing import load, stats
    out = {}
    s0, _ = steps(os.path.join(res, "steps_" + ref))
    t0 = load(os.path.join(res, "plugin_" + ref))
    e0 = events(os.path.join(res, "events_%s.csv" % ref))
    print("reference %s: %.2f CPU-s per event, %.2f million steps per event" % (ref, sum(w["event_loop_process_cpu_s"] for w in t0.values()) / len(e0),
                                                                              sum(s0.values()) / 1e6))
    for arm in arms:
        t1 = load(os.path.join(res, "plugin_" + arm))
        if sorted(t1) != sorted(t0):
            sys.exit(arm + ": other workers than the reference")
        c = stats([(t0[w]["event_loop_process_cpu_s"], t1[w]["event_loop_process_cpu_s"]) for w in sorted(t0)])
        s1, nstep = steps(os.path.join(res, "steps_" + arm))
        e1 = events(os.path.join(res, "events_%s.csv" % arm))
        if sorted(e1) != sorted(e0):
            sys.exit(arm + ": other events than the reference")
        o = out[arm] = {"cpu_ratio": c["ratio_of_sums"], "cpu_error": c["stderr_log_ratio"], "events": len(e0), "step_events": nstep,
                        "steps_ratio": sum(s1.values()) / sum(s0.values()),
                        "steps": {"%s %s" % k: [s0.get(k, 0), s1.get(k, 0)] for k in sorted(set(s0) | set(s1))}}
        o["shifts"] = {q: shift(e0, e1, q) for q in next(iter(e0.values()))}
        o["failed"] = [q for q, (m, se) in o["shifts"].items() if len(e0) >= 256 and abs(m) - 3 * se > 0.1]
        print("\n%s: CPU %.3f +- %.3f, steps %.3f" % (arm, o["cpu_ratio"], o["cpu_error"], o["steps_ratio"]))
        print("  steps   " + ", ".join("%s %.3f" % (k, b / a) for k, (a, b) in o["steps"].items() if a))
        print("  shift % " + ", ".join("%s %+.2f(%.2f)" % (q, m, se) for q, (m, se) in o["shifts"].items()))
        print("  clearly outside 0.1%: " + (", ".join(o["failed"]) or ("none" if len(e0) >= 256 else "not judged below 256 events")))
    return out


def physics(res, ref, arms):
    runs = sorted(glob.glob(os.path.join(res, "run_*")))
    side = {a: {(os.path.basename(r),) + k: v for r in runs for k, v in events(os.path.join(r, "events_%s.csv" % a)).items()} for a in [ref] + arms}
    out = {}
    print("%d runs, %d events" % (len(runs), len(side[ref])))
    for a in arms:
        if sorted(side[a]) != sorted(side[ref]):
            sys.exit(a + ": other events than the reference")
        q = {k: shift(side[ref], side[a], k) for k in next(iter(side[ref].values()))}
        out[a] = {"events": len(side[ref]), "shifts": q, "failed": [k for k, (m, se) in q.items() if abs(m) - 3 * se > 0.1]}
        print("\n" + a)
        for k, (m, se) in q.items():
            print("  %-20s %+8.3f +- %.3f %%%s" % (k, m, se, "   clearly outside 0.1%" if k in out[a]["failed"] else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["extract", "report", "physics"])
    ap.add_argument("args", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.mode == "extract":
        return extract(*a.args)
    out = (report if a.mode == "report" else physics)(a.args[0], a.args[1], a.args[2:])
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
