#!/usr/bin/env python3
"""The output check of a gate batch whose tables are gone: everything that check_outputs.py asks for and that can still be read.

    check_kept.py --events 1280 --runs 80 --ref-summaries DIR <batch dir>...

Per run, from runs/<id>/ and summaries_cand/ of the batch: ddsim ended with code 0 and its log has no write error; run.json counts the events
in the Geant4 file; window.json and pandora_slices.json count the events that went through; the summary has every event once, no missing value,
the generator events of the reference, the record of the tables it was made from, and is no outlier against the reference (6 standard errors, as there).
The logs of the chain are searched for write errors. What can't be repeated: reading every table in full. event_summary.py read the columns it
needs from its tables when it made the summary. The tables that it doesn't read (particles_full, generator_particles) leave no record here. No quantity of the
gate comes from them.
"""
import argparse, glob, gzip, json, os, sys
import pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_outputs import ERR, WATCH, scan
from event_summary import READS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--runs", type=int, required=True, help="number of different runs that all batches have together")
    ap.add_argument("--ref-summaries", required=True)
    ap.add_argument("batch", nargs="+")
    a = ap.parse_args()
    bad, diff, n, logs, empty, seen = [], {}, 0, 0, 0, set()
    for b in a.batch:
        for p in sorted(glob.glob(b + "/runs/*")):
            r = int(os.path.basename(p)); tag = "%s run %d" % (b, r); n += 1; seen.add(r)
            try:
                clean = False
                with gzip.open(p + "/ddsim.log.gz", "rt", errors="replace") as f:
                    for line in f:
                        clean = clean or "G5_DDSIM_DONE rc=0" in line
                        if ERR.search(line):
                            bad.append("%s: %s" % (tag, line.strip()[:160]))
                if not clean:
                    bad.append(tag + ": no clean end of ddsim")
                j, w, q = (json.load(open("%s/%s.json" % (p, x))) for x in ("run", "window", "pandora_slices"))
                if j["rc"] != 0 or int(j["events_in_file"]) != a.events or w["events"] != a.events or not q["n_input_entries"] == q["n_events"] == a.events:
                    bad.append(tag + ": event counts %s %s %s %s" % (j["events_in_file"], w["events"], q["n_input_entries"], q["n_events"]))
                path = "%s/summaries_cand/run_%d.parquet" % (b, r)
                made = json.loads((pq.read_schema(path).metadata or {}).get(b"g5_inputs", b"{}"))
                missing = [t for t in READS if not any(t in k.replace(".", "/").split("/") for k in made)]
                if missing:
                    bad.append("%s: the summary has no record of %s, only of %s" % (tag, missing, sorted(made)[:3]))
                s, ref = (pq.read_table(x).to_pandas().sort_values("gen_event").reset_index(drop=True) for x in (path, "%s/run_%d.parquet" % (a.ref_summaries, r)))
                if len(s) != a.events or s["gen_event"].nunique() != a.events or s[WATCH].isna().any().any() or not s["gen_event"].equals(ref["gen_event"]):
                    bad.append(tag + ": events of the summary")
                for c in ("tracker_simhits", "calo_cells", "particles"):
                    empty += int((s[c] == 0).sum())
                    if (s[c] == 0).sum() != (ref[c] == 0).sum():
                        bad.append("%s: %d empty events in %s, %d in the reference" % (tag, (s[c] == 0).sum(), c, (ref[c] == 0).sum()))
                for c in WATCH:
                    d = s[c].astype(float) - ref[c].astype(float)
                    diff.setdefault(c, {})[tag] = d.mean(), d.std(ddof=1) / len(d) ** 0.5
            except Exception as e:
                bad.append("%s: %s: %s" % (tag, type(e).__name__, str(e)[:200]))
        for f in glob.glob(b + "/**/*.log", recursive=True) + glob.glob(b + "/chain_cand/**/*.txt", recursive=True):
            logs += 1
            scan(f, bad)
    if not n == len(seen) == a.runs:
        bad.append("%d run directories with %d different runs, %d expected" % (n, len(seen), a.runs))
    worst = 0
    for c, x in diff.items():
        total = sum(m for m, _ in x.values())
        for tag, (m, se) in x.items():
            if len(x) > 3 and se > 0:
                z = abs(m - (total - m) / (len(x) - 1)) / se
                worst = max(worst, z)
                if z > 6:
                    bad.append("%s: %s is %.1f standard errors from the other runs" % (tag, c, z))
    for b in bad:
        print("BAD " + b)
    print("kept outputs: %s; %d runs, %d logs, %d empty-event entries, largest run-to-run deviation %.1f standard errors" % ("FAILED" if bad or not n else "passed", n, logs, empty, worst))
    return 1 if bad or not n else 0


if __name__ == "__main__":
    sys.exit(main())
