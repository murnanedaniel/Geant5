#!/usr/bin/env python3
"""Merge and summarise field and navigation census files (G5Census*Action of bench/plugin).

    python3 bench/census_report.py census1.json [census2.json ...] [--json out.json]

Prints, per subdetector: steps by particle class, the share of charged steps whose pre-step
point has zero field, field calls per charged step, and the depth of the touchable history
at boundary crossings; then the mothers with the most boundary crossings and the logical
volumes of the calorimeters (depth, daughters, voxels, smartless).
"""
import argparse
import collections
import json


def load(paths):
    out = {"events": 0, "field_calls": collections.Counter(), "cells": collections.Counter(),
           "depth_b": collections.defaultdict(lambda: [0] * 25), "depth_a": collections.defaultdict(lambda: [0] * 25),
           "mothers": collections.Counter(), "daughters": {}, "volumes": None}
    for p in paths:
        d = json.load(open(p))
        out["events"] += d["events"]
        out["field_calls"].update(d["field_calls"])
        for c in d["cells"]:
            key = (c["subdet"], c["class"], c["b_zero"], c["boundary"])
            out["cells"][key + ("steps",)] += c["steps"]
            out["cells"][key + ("calls",)] += c["field_calls"]
        for name, h in d["depth"].items():
            for i, v in enumerate(h["boundary"]):
                out["depth_b"][name][i] += v
            for i, v in enumerate(h["all"]):
                out["depth_a"][name][i] += v
        for m in d["boundary_by_mother"]:
            out["mothers"][m["mother"]] += m["crossings"]
            out["daughters"][m["mother"]] = m["daughters"]
        if out["volumes"] is None:
            out["volumes"] = d["volumes"]
    return out


CHARGED = ("e-", "e+", "other_charged")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    c = load(a.files)
    ev = c["events"]
    fc = c["field_calls"]
    tot_calls = fc["zero"] + fc["nonzero"]
    print(f"events {ev}")
    print(f"field calls per event {tot_calls / ev:,.0f}: zero field {fc['zero'] / tot_calls:.1%}, "
          f"outside r<1200 |z|<3000 {fc['outside'] / tot_calls:.1%}")

    subdets = sorted({k[0] for k in c["cells"]})
    rows = []
    for s in subdets:
        def tot(cls=None, bz=None, bd=None, what="steps"):
            return sum(v for k, v in c["cells"].items()
                       if k[0] == s and k[4] == what and (cls is None or k[1] in cls)
                       and (bz is None or k[2] == bz) and (bd is None or k[3] == bd))
        steps = tot()
        ch = tot(CHARGED)
        ch_bz = tot(CHARGED, True)
        calls = tot(what="calls")
        calls_bz = tot(bz=True, what="calls")
        rows.append({
            "subdet": s, "steps_per_event": steps / ev, "charged_steps_per_event": ch / ev,
            "charged_bzero_share": ch_bz / ch if ch else 0.0, "field_calls_per_event": calls / ev,
            "field_calls_bzero_per_event": calls_bz / ev, "calls_per_charged_step": calls / ch if ch else 0.0,
            "boundary_share": tot(bd=True) / steps if steps else 0.0,
            "gamma": tot(("gamma",)) / ev, "neutron": tot(("neutron",)) / ev, "e": tot(("e-", "e+")) / ev,
        })
    rows.sort(key=lambda r: -r["steps_per_event"])
    print()
    print(f"{'subdetector':28s} {'steps/ev':>10s} {'charged/ev':>10s} {'B=0 chg':>8s} {'calls/ev':>10s} "
          f"{'calls B=0':>10s} {'calls/chg':>9s} {'bound':>6s}")
    for r in rows:
        print(f"{r['subdet'][:28]:28s} {r['steps_per_event']:10,.0f} {r['charged_steps_per_event']:10,.0f} "
              f"{r['charged_bzero_share']:8.1%} {r['field_calls_per_event']:10,.0f} {r['field_calls_bzero_per_event']:10,.0f} "
              f"{r['calls_per_charged_step']:9.2f} {r['boundary_share']:6.1%}")
    all_calls = sum(r["field_calls_per_event"] for r in rows)
    bz_calls = sum(r["field_calls_bzero_per_event"] for r in rows)
    print(f"field calls charged to steps whose pre-step point has B=0: {bz_calls / all_calls:.1%}")

    print("\ndepth of the touchable history at the post-step point of boundary steps (share per subdetector)")
    for r in rows[:10]:
        h = c["depth_b"][r["subdet"]]
        n = sum(h)
        if not n:
            continue
        mean = sum(i * v for i, v in enumerate(h)) / n
        top = ", ".join(f"{i}:{v / n:.0%}" for i, v in enumerate(h) if v / n >= 0.02)
        print(f"  {r['subdet'][:28]:28s} mean {mean:4.1f}  {top}")

    print("\nmothers with the most boundary crossings (per event)")
    for m, n in c["mothers"].most_common(15):
        print(f"  {n / ev:12,.0f}  daughters {c['daughters'].get(m, 0):5d}  {m}")

    vols = c["volumes"] or []
    print(f"\nlogical volumes {len(vols)}; max depth {max((v['depth'] for v in vols), default=0)}; "
          f"with voxels {sum(v['voxels'] for v in vols)}; "
          f"field managers: {collections.Counter(v['field_manager'] for v in vols)}")
    big = sorted(vols, key=lambda v: -v["daughters"])[:12]
    for v in big:
        print(f"  daughters {v['daughters']:5d} depth {v['depth']:2d} voxels {str(v['voxels']):5s} "
              f"smartless {v['smartless']:.1f} {v['solid']:10s} {v['name'][:60]}")
    if a.json:
        json.dump({"events": ev, "field_calls": dict(fc), "subdets": rows,
                   "mothers": c["mothers"].most_common(50)}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
