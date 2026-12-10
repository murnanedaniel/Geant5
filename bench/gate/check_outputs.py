#!/usr/bin/env python3
"""Are the files of a gate complete? A failed write would otherwise look like a physics shift.

    check_outputs.py --runs 1000 1002 ... --events 1280 --arm NAME:G4_DIR:CHAIN_RUNS_DIR:SUMMARY_DIR [--arm ...]
                     [--tables NAME ...] [--recompute] [--logs DIR ...]

For every run of every arm, from the files themselves and not from return codes:
  Geant4        ddsim.log ends with rc=0 and holds no write error; the output exists and is not empty
  window        window.json counts the requested events, read from the Geant4 file to its end
  tables        every table of --tables is there, by name (default: all that the chain writes). Every parquet table can be read in full, and holds each event once; the same events in every table
  Pandora       (if pfos is among the tables) pandora_slices.json counts the requested events at its input and output
  summary       one row per event, no missing value, and made from these tables: the SHA-256 of each table, which
                event_summary.py writes into the summary, is that of the file. For summaries made before that,
                --recompute makes the summary again from the tables and compares every value but the generator
                names, which need the generator file.
  empty events  events without a simhit, a calorimeter cell or a particle: the same number in all arms of a run
  outliers      the mean of a run against the same run of the first arm, per quantity: a run more than 6 standard
                errors from the mean of the other runs is reported (a truncated column would show here)
--logs: every *.log and *.txt below these directories is searched for write errors as well.
Exit code 0 only if nothing is found.
"""
import argparse, glob, json, os, re, sys
import numpy as np
import pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import event_summary

ERR = re.compile(r"no space left|quota exceeded|write error|error writing|input/output error|WriteBuffer|SysError|basket's WriteBuffer failed|"
                 r"probably not closed|Truncated|ArrowIOError|short write", re.I)
WATCH = ["tracker_simhits", "tracker_hits", "tracks", "particles", "calo_cells", "calo_energy", "pfos", "pfo_energy"]


TABLES = ["tracker_simhits", "tracker_hits", "tracks", "truth_tracks", "particles", "calo_cells", "calo_clusters", "pfos", "particles_full",
          "generator_particles"]


def from_tables(summary, d, recompute):
    """None if the summary was made from the tables in d, else what is wrong."""
    meta = pq.read_schema(summary).metadata or {}
    if b"g5_inputs" in meta:
        want, have = json.loads(meta[b"g5_inputs"]), event_summary.table_hashes(d)
        return None if want and want == have else "made from other tables: %s" % sorted(k for k in {*want, *have} if want.get(k) != have.get(k))[:5]
    if not recompute:
        return "no record of its tables, and no --recompute"
    s = pq.read_table(summary).to_pandas().sort_values("event_id").reset_index(drop=True)
    x = event_summary.summarise(d, int(s["run"][0]))
    if set(s) - {"gen_event", "gen_file"} != set(x):
        return "other columns than its tables give"
    off = [c for c in x if not np.array_equal(x[c].to_numpy(), s[c].to_numpy())]
    return "other values than its tables give: %s" % off[:5] if off else None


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
    ap.add_argument("--tables", nargs="+", default=TABLES)
    ap.add_argument("--recompute", action="store_true")
    ap.add_argument("--logs", nargs="*", default=[])
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    bad, sums, empty, files = [], {}, {}, 0
    calo = "calo_cells" in a.tables
    watch = [c for c in WATCH if calo or not c.startswith(("calo", "pfo"))]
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
                p = json.load(open(d + "/pandora_slices.json")) if "pfos" in a.tables else None
                if p and not p["n_input_entries"] == p["n_events"] == a.events:
                    bad.append("%s: Pandora %s of %s events" % (tag, p["n_events"], p["n_input_entries"]))
                ids = None
                missing = [t for t in a.tables if not glob.glob("%s/%s/*.parquet" % (d, t))]
                if missing:
                    bad.append("%s: no table %s" % (tag, ", ".join(missing)))
                for t in sorted(f for x in a.tables for f in glob.glob("%s/%s/*.parquet" % (d, x))):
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
                wrong = from_tables("%s/run_%d.parquet" % (summ, r), d, a.recompute)
                if wrong:
                    bad.append("%s: summary %s" % (tag, wrong))
                s = pq.read_table("%s/run_%d.parquet" % (summ, r)).to_pandas().sort_values("gen_event").reset_index(drop=True)
                if len(s) != a.events or s["gen_event"].nunique() != a.events or s[watch].isna().any().any():
                    bad.append("%s: summary has %d rows, %d events, or missing values" % (tag, len(s), s["gen_event"].nunique()))
                sums[name, r] = s
                empty[name, r] = [int((s[c] == 0).sum()) for c in ("tracker_simhits", "calo_cells", "particles") if c in watch]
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
        for c in watch:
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
