#!/usr/bin/env python3
"""Is a repeated run the same simulation as the one a gate kept the record of?

    same_repeat.py <kept runs/<id>> <repeated runs/<id>> --layers layers_<id>_cand.npz --cells cells_<id>_cand.npz --ref-layers REF.npz
                   --summary run_<id>.parquet --code DIR --events 1280 [--json FILE]

1. The simulation. Equal have to be: seed, input, threads, commit, DD4hep and configuration of run.json; the counts that the log has for the whole run
(electrons dropped when made, tracks stopped at the limit and born past it, tracks and steps that finish a hit, photon and neutron walks, e-/e+ steps,
calls of the zero-field driver); every count of window.json, with the particles of each event as a sorted list, because the order of the events in the file depends on the threads.
2. The layer file of this run:
  run      the run id is the same in both directories, in run.json and in the names of the three files. DIR is the code that wrote the layer file: its commit has to be
           the one in run.json, without changes;
  events   the event keys are those of the reference and of the cell file;
  summary  the cells above threshold per event follow the summary that the gate kept, in all (correlation above 0.999) and in each of the four calorimeters
           (above 0.99). They aren't equal, because the summary is made after digitisation;
  layers   in the two HCal parts all cells, cells and energy above threshold and energy are summed again for every event and layer, from the cell ids and energies that
           bench/pileup_overlay.py wrote from the same Geant4 file. They have to be equal.
Not tested: the order of the layers in the two ECal parts. The gate has no values per layer, and the cell file has only the HCal. The same loop of em_layers.py
fills all four calorimeters. With --json the hashes of the files and all results are written.
"""
import argparse, gzip, hashlib, json, os, re, subprocess, sys
import numpy as np
import pyarrow.parquet as pq

LINES = {"dropped": r"^G5_EM_SETTINGS stopped_when_made=.*$", "window": r"^G5_WINDOW .*$", "finish": r"^G5_WINDOW_FINISH .*$", "walk gamma": r"^G5_SLAB_WALK gamma tracks=.*$",
         "walk neutron": r"^G5_SLAB_WALK neutron tracks=.*$", "e-": r"^G5_ELECTRON_MANAGER e- mode=.*$", "e+": r"^G5_ELECTRON_MANAGER e\+ mode=.*$", "zero field": r"^G5_ZERO_FIELD mode=.*$"}

SUMMARY = {"ECalBarrel": (10,), "ECalEndcap": (9, 11), "HCalBarrel": (13,), "HCalEndcap": (12, 14)}   # calo_cells_det<n> of the summaries
CALO = ["ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap"]   # order and threshold as in bench/em_layers.py
HCAL_THRESHOLD = 250e-6
UNTESTED = "not tested: the order of the layers in the ECal barrel and endcap"


def hcal_layers(cells, name, events, layers):
    """All cells, cells above threshold, energy and energy above threshold per event and layer, from the single cells."""
    event = np.repeat(np.arange(events), cells["n_" + name])
    layer = ((cells["id_" + name] >> np.uint64(16)) & np.uint64(63)).astype(int)
    e = cells["e_" + name].astype(float)
    if len(layer) and layer.max() >= layers:
        raise ValueError("%s has a layer %d" % (name, layer.max()))
    add = lambda w: np.bincount(event * layers + layer, weights=w, minlength=events * layers).reshape(events, layers)
    over = e > HCAL_THRESHOLD
    return {"cells": add(None), "above": add(over * 1.0), "energy": add(e), "above_e": add(over * e)}


def check_layers(layers, cells, ref_key, summary, events):
    """(what is wrong, correlations). layers, cells: the two files; summary: cells per event, in all and per calorimeter, in the order of the events."""
    number = np.array([int(str(x).split("/")[-1]) for x in layers["key"]])
    if len(number) != events or not np.array_equal(layers["key"], ref_key):
        return ["the layer file has other events than the reference"], {}
    if not np.array_equal(number, cells["number"]) or len(summary["all"]) != events:
        return ["the cell file or the summary has other events than the layer file"], {}
    bad, n = [], layers["above"].sum(2)
    r = {"all": float(np.corrcoef(n.sum(1), summary["all"])[0, 1]), **{c: float(np.corrcoef(n[:, i], summary[c])[0, 1]) for i, c in enumerate(CALO)}}
    bad += ["the cells of the layer file don't follow those of the kept summary: %s, correlation %.5f" % x for x in r.items() if not x[1] > (0.999 if x[0] == "all" else 0.99)]
    for c in ("HCalBarrel", "HCalEndcap"):
        for k, v in hcal_layers(cells, c, events, layers["cells"].shape[2]).items():
            if not np.array_equal(v, layers[k][:, CALO.index(c)]):
                bad.append("%s, %s per layer: not the sum of the single cells" % (c, k))
    return bad, r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kept"); ap.add_argument("new")
    ap.add_argument("--layers", required=True); ap.add_argument("--ref-layers", required=True); ap.add_argument("--events", type=int, required=True); ap.add_argument("--summary", required=True)
    ap.add_argument("--cells", required=True); ap.add_argument("--code", required=True); ap.add_argument("--json")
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
    run = os.path.basename(os.path.normpath(a.new)); repeated = json.load(open(a.new + "/run.json"))
    names = [os.path.basename(os.path.normpath(a.kept)), str(repeated["run"])] + [re.sub(r"^(layers|cells|run)_(\d+)(_cand)?\.(npz|parquet)$", r"\2", os.path.basename(p)) for p in (a.layers, a.cells, a.summary)]
    if set(names) != {run}:
        bad.append("not all files are of run %s: %s" % (run, names))
    git = lambda *x: subprocess.run(["git", "-C", a.code, *x], stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout.strip()
    if git("rev-parse", "HEAD") != repeated["commit"] or git("status", "--porcelain"):
        bad.append("the code that wrote the layer file isn't the commit of run.json")
    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    s = pq.read_table(a.summary).to_pandas().sort_values("gen_event")
    table = {"all": s["calo_cells"].to_numpy(), **{c: sum(s["calo_cells_det%d" % d] for d in SUMMARY[c]).to_numpy() for c in CALO}}
    if set(s["run"]) != {int(run)}:
        bad.append("the summary is of another run")
    c = {k: v for k, v in np.load(a.layers).items()}
    wrong, r = check_layers(c, np.load(a.cells), np.load(a.ref_layers)["key"], table, a.events)
    bad += wrong; n += 1
    if a.json:
        json.dump({"run": int(run), "same": not bad, "problems": bad, "correlation_with_summary": r, "hcal_layers": "equal to the sums of the single cells" if r and not wrong else "not confirmed", "untested": UNTESTED,
                   "layer_file": os.path.abspath(a.layers), "sha256": {"layers": sha(a.layers), "cells": sha(a.cells), "summary": sha(a.summary), "em_layers.py": sha(a.code + "/bench/em_layers.py")},
                   "event_keys_sha256": hashlib.sha256("\n".join(map(str, c["key"])).encode()).hexdigest(), "code_commit": repeated["commit"]}, open(a.json, "w"), indent=1)
    for b in bad:
        print("BAD " + b)
    print("run %s: %s, %d records compared; %s; %s" % (run, "NOT THE SAME" if bad else "the same as the kept run", n, "HCal layers not confirmed" if wrong else "HCal layers equal to the sums of the single cells", UNTESTED))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
