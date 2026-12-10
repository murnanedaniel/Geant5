#!/usr/bin/env python3
"""Diagnostic of three particle-flow energies, made after the result of the null-field gate. It changes no verdict.

  pflow_outliers.py events --ref <dir of summaries> --test <dir> [<dir> ...] -o out.json
      How much the events with the largest difference of the particle-flow energy contribute to each shift.
  pflow_outliers.py objects --ref-chain <chain> --test-chain <chain> --ref-summaries <dir or file> --test-summaries <dir>
                            --runs 1000 1002 ... -o out.json     (in the image: needs uproot)
      The shifts with and without the charged objects whose track has a large fitted momentum uncertainty, left out of
      both samples. Run R is in <chain>/runs/<R - 1000>.

Fixed before the first run of this script on a null-field table, from stock run 1026 alone:
  CUT    relative uncertainty err(q/p) / |q/p| of the track above 0.10: 0.12% of the charged objects of that run and
         1.6% of their energy
  SHARE  20 of 7,680 event pairs, the number that held most of the variance in batch 2 of the gate
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd

CUT = 0.10
SHARE = 20 / 7680
KEY = ["run", "gen_event"]
NAMES = ["pfo_energy", "pfo_energy_neutral_hadron", "energy_per_pfo"]


def table(paths):
    files = [f for p in paths for f in ([p] if os.path.isfile(p) else sorted(glob.glob(os.path.join(p, "run_*.parquet"))))]
    return pd.concat([pd.read_parquet(f) for f in files]).set_index(KEY).sort_index()


def contributions(t, r):
    """Per event, in percent of the reference: the means of these arrays are the shifts. The ratio is linearised."""
    d = {n: 100 * (t[n] - r[n]).to_numpy() / r[n].mean() for n in NAMES[:2]}
    part = {}
    for s, x in (("t", t), ("r", r)):
        m = x.pfo_energy.mean() / x.pfos.mean()
        part[s] = (x.pfo_energy - m * x.pfos).to_numpy() / x.pfos.mean(), m
    m = part["r"][1]
    d[NAMES[2]] = 100 * ((part["t"][1] - m) + part["t"][0] - part["r"][0]) / m
    return d


def shifts(t, r):
    return {n: {"shift_percent": x.mean(), "stderr_percent": x.std(ddof=1) / len(x) ** 0.5} for n, x in contributions(t, r).items()}


def events(a):
    t, r = table(a.test), table([a.ref])
    r = r.loc[t.index]
    k = round(SHARE * len(t))
    pick = np.zeros(len(t), bool)
    pick[np.argsort(-np.abs((t.pfo_energy - r.pfo_energy).to_numpy()))[:k]] = True
    out = {"events": len(t), "outlier_events": k}
    for n, x in contributions(t, r).items():
        v = (x - x.mean()) ** 2
        rest = x[~pick]
        out[n] = {"shift_percent": x.mean(), "stderr_percent": x.std(ddof=1) / len(x) ** 0.5,
                  "from_outlier_events": x[pick].sum() / len(x), "from_other_events": rest.sum() / len(x),
                  "variance_share_of_outlier_events": v[pick].sum() / v.sum(),
                  "shift_without_them": rest.mean(), "stderr_without_them": rest.std(ddof=1) / len(rest) ** 0.5}
    return out


def flagged(chain, run):
    """Per event: number and energy of the charged objects above the cut."""
    import pyarrow.parquet as pq
    import uproot
    d = "%s/runs/%d" % (chain, run - 1000)

    def rd(name, cols):
        files = sorted(glob.glob("%s/%s/*.parquet" % (d, name)))
        return pd.concat([pq.read_table(f, columns=["event_id"] + cols).to_pandas() for f in files]).set_index("event_id")
    p = rd("pfos", ["charge", "energy", "track_ids"])
    f = uproot.open(d + "/tracksummary_ambi.root")
    s = f[[k for k in f.keys() if "tracksummary" in k][0]]
    b = {k: s[k].array(library="np") for k in ("event_nr", "track_nr", "eQOP_fit", "err_eQOP_fit")}
    fit = {int(np.ravel(v)[0]): dict(zip(np.asarray(b["track_nr"][i]).tolist(), np.abs(np.asarray(b["err_eQOP_fit"][i]) / np.asarray(b["eQOP_fit"][i]))))
           for i, v in enumerate(b["event_nr"])}
    rows = []
    for e, charge, energy, tracks in zip(p.index, p.charge, p.energy, p.track_ids):
        n = en = seen = 0
        for j in np.nonzero(np.asarray(charge) != 0)[0]:
            rel = [fit[e][i] for i in tracks[j] if i in fit[e]]
            if len(rel) != len(tracks[j]):
                raise SystemExit("run %d event %d: a track without a fit" % (run, e))
            seen += 1
            if rel and not max(rel) <= CUT:
                n, en = n + 1, en + float(energy[j])
        rows.append((run, e, seen, n, en))
    return pd.DataFrame(rows, columns=["run", "event_id", "charged", "cut_n", "cut_e"])


def objects(a):
    sums = {"test": table([a.test_summaries]), "ref": table([a.ref_summaries])}
    full, cut, info = {}, {}, {}
    for side, chain in (("test", a.test_chain), ("ref", a.ref_chain)):
        x = sums[side].reset_index()
        x = x[x.run.isin(a.runs)].merge(pd.concat([flagged(chain, r) for r in a.runs]), on=["run", "event_id"], how="left", validate="1:1")
        if x.cut_n.isna().any() or not (x.charged == x.pfos_charged).all():
            raise SystemExit(side + ": tables and summaries do not agree")
        x = x.set_index(KEY).sort_index()
        full[side] = x
        cut[side] = x.assign(pfo_energy=x.pfo_energy - x.cut_e, pfos=x.pfos - x.cut_n)
        info[side] = {"charged_objects": int(x.charged.sum()), "left_out": int(x.cut_n.sum()), "energy_share_left_out_percent": 100 * x.cut_e.sum() / x.pfo_energy_charged.sum()}
    if not full["test"].index.equals(full["ref"].index):
        raise SystemExit("the events of the two samples do not pair")
    return {"cut_relative_uncertainty": CUT, "runs": a.runs, "events": len(full["ref"]), "objects": info,
            "all_objects": shifts(full["test"], full["ref"]), "without_objects_above_cut": shifts(cut["test"], cut["ref"])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    e = sub.add_parser("events")
    e.add_argument("--ref", required=True)
    e.add_argument("--test", nargs="+", required=True)
    o = sub.add_parser("objects")
    for n in ("--ref-chain", "--test-chain", "--ref-summaries", "--test-summaries"):
        o.add_argument(n, required=True)
    o.add_argument("--runs", nargs="+", type=int, required=True)
    for p in (e, o):
        p.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    out = {"events": events, "objects": objects}[a.mode](a)
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
