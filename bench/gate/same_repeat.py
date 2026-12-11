#!/usr/bin/env python3
"""Is a repeated run the same simulation as the one a gate kept the record of?

    same_repeat.py <kept runs/<id>> <repeated runs/<id>> --layers NEW.npz --ref-layers REF.npz --summary run_<id>.parquet --events 1280

Compared, and all have to be equal: seed, input, threads, commit, DD4hep and configuration of run.json; the counts that the log has for the whole run
(electrons dropped when made, tracks stopped at the limit and born past it, tracks and steps that finish a hit, photon and neutron walks, e-/e+ steps,
calls of the zero-field driver); every count of window.json, with the particles of each event as a sorted list, because the order of the events in the file depends on the threads.
The layer file has to hold the events of the reference, and its number of cells above threshold per event has to follow the cells in the summary that the gate kept
(correlation above 0.999). The two aren't equal, because the summary is made after digitisation.
"""
import argparse, gzip, json, re, sys
import numpy as np
import pyarrow.parquet as pq

LINES = {"dropped": r"^G5_EM_SETTINGS stopped_when_made=.*$", "window": r"^G5_WINDOW .*$", "finish": r"^G5_WINDOW_FINISH .*$", "walk gamma": r"^G5_SLAB_WALK gamma tracks=.*$",
         "walk neutron": r"^G5_SLAB_WALK neutron tracks=.*$", "e-": r"^G5_ELECTRON_MANAGER e- mode=.*$", "e+": r"^G5_ELECTRON_MANAGER e\+ mode=.*$", "zero field": r"^G5_ZERO_FIELD mode=.*$"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kept"); ap.add_argument("new")
    ap.add_argument("--layers", required=True); ap.add_argument("--ref-layers", required=True); ap.add_argument("--events", type=int, required=True); ap.add_argument("--summary", required=True)
    a = ap.parse_args()
    bad, n = [], 0
    k, r = (json.load(open(d + "/run.json")) for d in (a.kept, a.new))
    for x in ("run", "seed", "events", "events_in_file", "threads", "rc", "commit", "input_sha256", "dd4hep", "config"):
        n += 1
        if k[x] != r[x]:
            bad.append("run.json %s: %s, now %s" % (x, k[x], r[x]))
    k, r = (gzip.open(d + "/ddsim.log.gz", "rt", errors="replace").read() for d in (a.kept, a.new))
    for name, pattern in LINES.items():
        x, y = re.findall(pattern, k, re.M), re.findall(pattern, r, re.M)
        n += 1
        if x != y or len(x) > 1 or (not x and name != "dropped"):
            bad.append("log, %s: %s, now %s" % (name, x, y))
    k, r = (json.load(open(d + "/window.json")) for d in (a.kept, a.new))
    for d in (k, r):
        d["particles_per_event"] = sorted(d["particles_per_event"])
    n += len(k)
    bad += ["window.json %s: %s, now %s" % (x, str(k.get(x))[:60], str(r.get(x))[:60]) for x in sorted({*k, *r}) if k.get(x) != r.get(x)]
    c, f = np.load(a.layers), np.load(a.ref_layers)
    if len(c["key"]) != a.events or not np.array_equal(c["key"], f["key"]):
        bad.append("the layer file has other events than the reference")
    s = pq.read_table(a.summary, columns=["gen_event", "calo_cells"]).to_pandas().sort_values("gen_event")
    order = np.argsort([int(str(x).split("/")[-1]) for x in c["key"]])
    cells = c["above"].sum((1, 2))[order]
    n += 1
    if len(cells) != len(s) or not np.corrcoef(cells, s["calo_cells"])[0, 1] > 0.999:
        bad.append("the cells of the layer file don't follow those of the kept summary")
    for b in bad:
        print("BAD " + b)
    print("run %s: %s, %d records compared" % (a.new.rstrip("/").split("/")[-1], "NOT THE SAME" if bad else "the same as the kept run", n))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
