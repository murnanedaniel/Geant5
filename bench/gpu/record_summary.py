#!/usr/bin/env python3
"""Summary of the step record of G5StepRecord (bench/plugin/src/Geant5StepRecord.cpp, docs/benchmarks/gpu_step_ceiling.md).

    record_summary.py <record dir> [-o summary.json]

Each steps_<pid>_<n>.bin file is one process; the events of a process are told apart by their event number. Per event:
steps by particle and calorimeter, roots (tracks of kind 1 and 2), steps per root, random numbers per step, planes walked
by photons before a step, secondaries per step and the processes that limited the steps.
"""
import argparse, glob, json, os, re
import numpy as np

STEP = np.dtype([("event", "<i4"), ("track", "<i4"), ("pdg", "<i4"), ("step", "<i4"), ("call", "<i4"), ("process", "<i4"),
                 ("status", "<i4"), ("couple", "<i4"), ("volume", "<i4"), ("nsec", "<i4"), ("draws", "<i4"), ("planes", "<i4"),
                 ("pre", "<f8", 4), ("post", "<f8", 4), ("e0", "<f8"), ("e1", "<f8"), ("edep", "<f8"), ("length", "<f8"),
                 ("safety", "<f8"), ("dir0", "<f8", 3), ("dir1", "<f8", 3)])
TRACK = np.dtype([("event", "<i4"), ("track", "<i4"), ("parent", "<i4"), ("pdg", "<i4"), ("kind", "<i4"), ("process", "<i4"),
                  ("couple", "<i4"), ("volume", "<i4"), ("steps", "<i4"), ("status", "<i4"), ("ekin", "<f8"), ("x", "<f8", 3),
                  ("time", "<f8"), ("dir", "<f8", 3)])
assert STEP.itemsize == 200 and TRACK.itemsize == 104
PART = {11: "e-", -11: "e+", 22: "gamma"}
PROC = {2002: "eIoni", 2003: "eBrem", 2005: "annihil", 2010: "msc", 2012: "phot", 2013: "compt", 2014: "conv", 2011: "Rayl",
        2001: "CoulombScat", 1091: "Transportation", 1092: "CoupledTransportation", 7001: "UserSpecialCut", 7002: "StepLimiter"}


def detector(name):
    m = re.match(r"(ECal|HCal)(Barrel|Endcap)", name)
    return m.group(1) if m else "other"


def quantiles(x, qs=(0.5, 0.9, 0.99, 0.999)):
    return {"mean": round(float(x.mean()), 3), **{"q%g" % (100 * q): float(np.quantile(x, q)) for q in qs}, "max": int(x.max())} if len(x) else {}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("dir"); ap.add_argument("-o"); a = ap.parse_args()
    tot = {"events": 0, "steps": {}, "roots": {}, "processes": {}}
    draws_all, planes_all, sec_all, per_root, per_event = {}, [], [], [], []
    for sf in sorted(glob.glob(os.path.join(a.dir, "steps_*.bin"))):
        key = sf[len(os.path.join(a.dir, "steps_")):-4]
        S = np.fromfile(sf, STEP); T = np.fromfile(os.path.join(a.dir, "tracks_%s.bin" % key), TRACK)
        names = {}
        for line in open(os.path.join(a.dir, "names_%s.txt" % key)):
            w = line.split(); names[int(w[1])] = (w[2], w[3], w[4] if len(w) > 4 else "")
        det = np.array([detector(names[v][2]) for v in range(len(names))]) if names else np.array([])
        for ev in np.unique(S["event"]):
            s = S[S["event"] == ev]; t = T[T["event"] == ev]; tot["events"] += 1
            d = det[s["volume"]]
            row = {"steps": int(len(s))}
            for pdg, pn in PART.items():
                for dn in ("ECal", "HCal"):
                    n = int(((s["pdg"] == pdg) & (d == dn)).sum()); row["%s %s" % (pn, dn)] = n
                    tot["steps"]["%s %s" % (pn, dn)] = tot["steps"].get("%s %s" % (pn, dn), 0) + n
            starts = t[t["kind"] != 3]
            root = {}
            for r in starts:
                k, tr = int(r["kind"]), int(r["track"])
                if k in (1, 2): root[tr] = tr
                elif k == 0: root[tr] = root.get(int(r["parent"]), -1)
            for k, name in ((0, "born_from_calo_em"), (1, "roots_born"), (2, "roots_entered"), (4, "reentered")):
                n = int((starts["kind"] == k).sum()); row[name] = n; tot["roots"][name] = tot["roots"].get(name, 0) + n
            rid = np.array([root.get(int(x), -1) for x in s["track"]])
            row["steps_without_root"] = int((rid < 0).sum())
            _, c = np.unique(rid[rid >= 0], return_counts=True); per_root.append(c)
            per_event.append(row)
            for pdg, pn in PART.items():
                m = s["pdg"] == pdg
                draws_all.setdefault(pn, []).append(s["draws"][m])
            planes_all.append(s["planes"][s["pdg"] == 22]); sec_all.append(s["nsec"])
            pr, pc = np.unique(s["process"], return_counts=True)
            for p, c in zip(pr, pc):
                nm = PROC.get(int(p), str(int(p))); tot["processes"][nm] = tot["processes"].get(nm, 0) + int(c)
    E = max(tot["events"], 1)
    out = {"events": tot["events"],
           "steps_per_event": {k: round(v / E) for k, v in tot["steps"].items()},
           "steps_per_event_total": round(sum(tot["steps"].values()) / E),
           "tracks_per_event": {k: round(v / E) for k, v in tot["roots"].items()},
           "process_share": {k: round(v / sum(tot["processes"].values()), 4) for k, v in sorted(tot["processes"].items(), key=lambda x: -x[1])},
           "draws_per_step": {k: quantiles(np.concatenate(v)) for k, v in draws_all.items()},
           "planes_walked_before_a_photon_step": quantiles(np.concatenate(planes_all)),
           "secondaries_per_step": quantiles(np.concatenate(sec_all)),
           "steps_per_root": quantiles(np.concatenate(per_root)),
           "per_event": per_event}
    print(json.dumps({k: v for k, v in out.items() if k != "per_event"}, indent=1))
    if a.o: json.dump(out, open(a.o, "w"), indent=1)


if __name__ == "__main__":
    main()
