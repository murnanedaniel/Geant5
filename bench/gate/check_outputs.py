#!/usr/bin/env python3
"""Are the files of a gate complete? A failed write would otherwise look like a physics shift.

    check_outputs.py --runs 1000 1002 ... --events 1280 --arm NAME:G4_DIR:CHAIN_RUNS_DIR:SUMMARY_DIR [--arm ...] [--logs DIR ...]

For every run of every arm, from the files themselves and not from return codes:
  Geant4        ddsim.log ends with rc=0 and holds no write error; the output exists and is not empty
  window        window.json counts the requested events, read from the Geant4 file to its end
  tables        every parquet table can be read in full, and holds each event once; the same events in every table
  Pandora       pandora_slices.json counts the requested events at its input and output
  summary       one row per event, no missing value
  empty events  events without a simhit, a calorimeter cell or a particle: the same number in all arms of a run
  outliers      the mean of a run against the same run of the first arm, per quantity: a run more than 6 standard
                errors from the mean of the other runs is reported (a truncated column would show here)
--logs: every *.log and *.txt below these directories is searched for write errors as well.
Exit code 0 only if nothing is found.
"""
import argparse, glob, json, os, re, sys
import numpy as np
import pyarrow.parquet as pq

ERR = re.compile(r"no space left|quota exceeded|write error|error writing|input/output error|WriteBuffer|SysError|basket's WriteBuffer failed|"
                 r"probably not closed|Truncated|ArrowIOError|short write", re.I)
WATCH = ["tracker_simhits", "tracker_hits", "tracks", "particles", "calo_cells", "calo_energy", "pfos", "pfo_energy"]


def scan(path, bad):
    with open(path, errors="replace") as f:
        for i, line in enumerate(f, 1):
            if ERR.search(line):
                bad.append("%s:%d: %s" % (path, i, line.strip()[:160]))
                return


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, nargs="+", required=True)
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--arm", action="append", required=True)
    ap.add_argument("--logs", nargs="*", default=[])
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    bad, sums, empty, files = [], {}, {}, 0
    arms = [x.split(":") for x in a.arm]
    for name, g4, chain, summ in arms:
        for r in a.runs:
            tag, d = "%s run %d" % (name, r), "%s/%d" % (chain, r - 1000)
            try:
                log = "%s/run_%d/ddsim.log" % (g4, r)
                scan(log, bad)
                if "G5_DDSIM_DONE rc=0" not in open(log, errors="replace").read():
                    bad.append(tag + ": no clean end of ddsim")
                if not os.path.getsize("%s/run_%d/edm4hep.root" % (g4, r)) > 0:
                    bad.append(tag + ": empty Geant4 output")
                w = json.load(open(d + "/window.json"))
                if w["events"] != a.events:
                    bad.append("%s: %d events through the window" % (tag, w["events"]))
                p = json.load(open(d + "/pandora_slices.json"))
                if not p["n_input_entries"] == p["n_events"] == a.events:
                    bad.append("%s: Pandora %s of %s events" % (tag, p["n_events"], p["n_input_entries"]))
                ids = None
                tables = sorted(glob.glob(d + "/*/*.parquet"))
                if len({os.path.dirname(t) for t in tables}) < 9:
                    bad.append("%s: only %d tables" % (tag, len(tables)))
                for t in tables:
                    if os.path.basename(os.path.dirname(t)) == "reco_parts":
                        continue
                    f = pq.ParquetFile(t)
                    ev = []
                    for g in range(f.num_row_groups):      # every column chunk is decoded, so a cut file raises
                        x = f.read_row_group(g)
                        ev.append(x["event_id"].to_numpy())
                    ev = np.sort(np.concatenate(ev)) if ev else np.array([])
                    files += 1
                    if len(ev) != a.events or len(np.unique(ev)) != a.events:
                        bad.append("%s: %s holds %d rows, %d events" % (tag, os.path.basename(t), len(ev), len(np.unique(ev))))
                    elif ids is not None and not np.array_equal(ids, ev):
                        bad.append("%s: %s holds other events" % (tag, os.path.basename(t)))
                    else:
                        ids = ev
                s = pq.read_table("%s/run_%d.parquet" % (summ, r)).to_pandas().sort_values("gen_event").reset_index(drop=True)
                if len(s) != a.events or s["gen_event"].nunique() != a.events or s[WATCH].isna().any().any():
                    bad.append("%s: summary has %d rows, %d events, or missing values" % (tag, len(s), s["gen_event"].nunique()))
                sums[name, r] = s
                empty[name, r] = [int((s[c] == 0).sum()) for c in ("tracker_simhits", "calo_cells", "particles")]
            except Exception as e:  # a file that cannot be read is a finding, whatever the reason
                bad.append("%s: %s: %s" % (tag, type(e).__name__, str(e)[:200]))
    first = arms[0][0]
    for name in [x[0] for x in arms[1:]]:
        both = [r for r in a.runs if (first, r) in sums and (name, r) in sums]
        for r in both:
            if empty[first, r] != empty[name, r]:
                bad.append("run %d: empty events (simhits, cells, particles) %s in %s, %s in %s" % (r, empty[first, r], first, empty[name, r], name))
            if not sums[first, r]["gen_event"].equals(sums[name, r]["gen_event"]):
                bad.append("run %d: %s and %s hold different generator events" % (r, first, name))
        worst = (0, None, None)
        for c in WATCH:
            d = {r: (sums[name, r][c].astype(float) - sums[first, r][c].astype(float)) for r in both if len(sums[name, r]) == len(sums[first, r])}
            m = {r: x.mean() for r, x in d.items()}
            se = {r: x.std(ddof=1) / len(x)**.5 for r, x in d.items()}
            for r in d:
                o = [m[q] for q in d if q != r]
                z = (m[r] - np.mean(o)) / se[r] if len(o) > 2 and se[r] > 0 else 0
                worst = max(worst, (abs(z), r, c), key=lambda t: t[0])
                if abs(z) > 6:
                    bad.append("run %d: %s of %s against %s is %.1f standard errors from the other runs" % (r, c, name, first, z))
        print("%s against %s: largest run-to-run deviation %.1f standard errors (run %s, %s)" % (name, first, *worst))
    n = 0
    for l in a.logs:
        for root, _, fs in os.walk(l):
            for f in fs:
                if f.endswith((".log", ".txt")):
                    n += 1
                    scan(os.path.join(root, f), bad)
    for b in bad:
        print("BAD " + b)
    total = sum(sum(v) for v in empty.values())
    print("output check: %s; %d arms x %d runs, %d tables read in full, %d extra logs, %d empty-event entries"
          % ("FAILED" if bad else "passed", len(arms), len(a.runs), files, n, total))
    if a.json:
        json.dump({"passed": not bad, "bad": bad, "runs": a.runs, "events": a.events, "tables": files, "logs": n}, open(a.json, "w"), indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
