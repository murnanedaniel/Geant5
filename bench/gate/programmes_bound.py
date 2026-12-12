#!/usr/bin/env python3
"""Recurring step sequences of e- and e+ (docs/benchmarks/shower_programmes.md) from bench/jobs/programmes_node.sh.

    programmes_bound.py <result dir> <directory of prog_*.bin> [--json out.json]

Times are time-stamp counter ticks less the cost of one read per interval. Shares of the event loop use the CPU time of the event loop
of the official pool. Train: events with an even id, which store the sequences; test: odd ids.
"""
import argparse
import glob
import json
import re

import numpy as np

REC = np.dtype([("h", "<u8"), ("steps", "<u4"), ("flags", "<u4"), ("train", "<u4"), ("test", "<u4"), ("ttrain", "<f8"), ("ttest", "<f8")])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result")
    ap.add_argument("bins")
    ap.add_argument("--json")
    ap.add_argument("--reference", type=float, default=83.6, help="official node-ms per event of the Geant4 stage (docs/hill_climb.md); "
                    "the pools of the job are short, so their own node-ms are dominated by the start")
    a = ap.parse_args()
    tot = {k: 0.0 for k in ("events_train", "events_test", "steps_train", "steps_test", "step_ticks_train", "step_ticks_test", "rest_ticks_train",
                            "rest_ticks_test", "empty_ticks", "empty_pairs", "sampled_steps")}
    parts = np.zeros(6)
    hz = []
    for line in open(f"{a.result}/programmes.txt"):
        f = dict(kv.split("=", 1) for kv in line.split()[2:])
        for k in tot:
            if k.startswith("events") and line.split()[1] != "e-":
                continue                                   # each thread counts its events once, with its e- manager
            tot[k] += float(f[k])
        parts += np.array([float(x) for x in f["parts"].split(",")])
        hz.append(float(f["tsc_hz"]))
    hz = float(np.mean(hz))
    empty = tot["empty_ticks"] / tot["empty_pairs"]
    files = sorted(glob.glob(f"{a.bins}/prog_*.bin"))
    r = np.concatenate([np.fromfile(f, dtype=REC) for f in files])
    u, inv = np.unique(r["h"], return_inverse=True)
    n = len(u)
    steps = np.zeros(n, np.int64); steps[inv] = r["steps"]
    calo = np.ones(n, bool); np.logical_and.at(calo, inv, (r["flags"] & 1) == 1)
    ntr = np.bincount(inv, r["train"].astype(float), n); nte = np.bincount(inv, r["test"].astype(float), n)
    ttr = np.bincount(inv, r["ttrain"], n) - ntr * steps * empty
    tte = np.bincount(inv, r["ttest"], n) - nte * steps * empty

    off = json.load(open(f"{a.result}/pool_official.json"))["pool"]
    node_ms = 3.6e6 / off["events_per_node_hour_outer"]
    loop_s = off["cpu_s_per_event_loop"]
    loop_ms = a.reference
    per_event = lambda ticks, events: ticks / hz / events / loop_s       # share of the event loop
    lean_tr = tot["step_ticks_train"] - tot["steps_train"] * empty
    lean_te = tot["step_ticks_test"] - tot["steps_test"] * empty
    ok = calo & (steps >= 4)
    rec = ok & (ntr >= 2)
    order = np.argsort(-ttr[rec])
    cum = np.cumsum(ttr[rec][order])
    need = lambda q: int(np.searchsorted(cum, q * cum[-1]) + 1) if len(cum) else 0
    seen = ok & (ntr >= 1)
    p = parts / tot["sampled_steps"] - empty
    p = np.maximum(p, 0)
    share = p / p.sum()
    names = ["discrete step lengths", "continuous step lengths and geometry", "continuous changes", "relocation", "discrete change", "rest"]
    out = {
        "events_train": tot["events_train"], "events_test": tot["events_test"], "sequences": n, "files": len(files),
        "node_ms_official": node_ms, "loop_node_ms": loop_ms, "tsc_hz": hz, "empty_ticks": empty,
        "lean_steps_share_of_loop_train": per_event(lean_tr, tot["events_train"]),
        "lean_steps_share_of_loop_test": per_event(lean_te, tot["events_test"]),
        "calo_4_16_share_of_loop_train": per_event(ttr[ok].sum(), tot["events_train"]),
        "recurring_share_of_loop_train": per_event(ttr[rec].sum(), tot["events_train"]),
        "distinct_recurring": int(rec.sum()), "distinct_for_50pct": need(0.5), "distinct_for_90pct": need(0.9),
        "test_seen_share_of_loop": per_event(tte[seen].sum(), tot["events_test"]),
        "test_seen_10_share_of_loop": per_event(tte[ok & (ntr >= 10)].sum(), tot["events_test"]),
        "ticks_per_lean_step": lean_tr / tot["steps_train"],
        "parts_ticks": dict(zip(names, p.tolist())), "parts_share": dict(zip(names, share.tolist())),
    }
    out["check_share_of_step"] = share[0] + share[1]
    out["recomputed_share_of_step"] = share[2] + share[4]
    out["left_out_share_of_step"] = share[3] + share[5]
    out["bound_share_of_loop"] = out["test_seen_share_of_loop"] * out["left_out_share_of_step"]
    out["bound_node_ms"] = out["bound_share_of_loop"] * loop_ms
    print(f"{len(files)} files, {n} distinct sequences, {tot['events_train']:.0f} train and {tot['events_test']:.0f} test events")
    print(f"short pool {node_ms:.2f} node-ms, reference {loop_ms:.1f}; {out['ticks_per_lean_step']:.0f} ticks per lean step, read {empty:.0f}")
    for k in ("lean_steps_share_of_loop_train", "calo_4_16_share_of_loop_train", "recurring_share_of_loop_train", "test_seen_share_of_loop",
              "test_seen_10_share_of_loop"):
        print(f"{k}: {out[k]:.2%}")
    print(f"distinct recurring sequences {out['distinct_recurring']}, for 50% of their time {out['distinct_for_50pct']}, for 90% {out['distinct_for_90pct']}")
    print("parts of a lean step: " + ", ".join(f"{k} {v:.1%}" for k, v in out["parts_share"].items()))
    print(f"check {out['check_share_of_step']:.1%}, computed again {out['recomputed_share_of_step']:.1%}, could be left out {out['left_out_share_of_step']:.1%}")
    print(f"bound: {out['bound_share_of_loop']:.2%} of the event loop, {out['bound_node_ms']:.2f} node-ms per event")
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
