#!/usr/bin/env python3
"""Breakdown of invisible time per track (docs/benchmarks/invisible_subtrees.md) from the cells of the census files.

    invisible_cells.py <result dir> [--json out.json]

A cell: particle, region, material, energy, global time and distance to a sensitive layer at the birth of a track. It holds the own
time of tracks whose subtree is invisible and of the others. Shares are of the time of all tracks.
"""
import argparse
import glob
import json
from collections import defaultdict

PART = ["e-", "e+", "gamma", "neutron", "other"]
WHERE = ["tracker", "ecal", "hcal", "other"]
TIME = ["<1 ns", "1-3 ns", "3-10 ns", "10-25.5 ns", "25.5-100 ns", ">100 ns"]
DIST = ["outside staves", "in sensitive", "<0.5 mm", "0.5-1", "1-2", "2-5", "5-10", "10-20", "20-50", ">50 mm"]
ENERGY = ["<32 keV", "32-100 keV", "0.1-0.32 MeV", "0.32-1 MeV", "1-3.2 MeV", "3.2-10 MeV", "10-32 MeV", "32-100 MeV", "0.1-0.32 GeV",
          "0.32-1 GeV", "1-3.2 GeV", "3.2-10 GeV", "10-32 GeV", ">32 GeV"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result")
    ap.add_argument("--json")
    ap.add_argument("--min-share", type=float, default=0.005)
    a = ap.parse_args()
    cells = defaultdict(lambda: [0.0] * 6)
    mats = {}
    total = 0.0
    for f in sorted(glob.glob(f"{a.result}/census/invisible_*.json")):
        d = json.load(open(f))
        mats.update(d.get("materials", {}))
        for c in d["cells"]:
            x = cells[tuple(c[:6])]
            for i in range(6):
                x[i] += c[6 + i]
    total = sum(x[2] + x[3] for x in cells.values())
    names = {"particle": lambda k: PART[k[0]], "region": lambda k: WHERE[k[1]], "material": lambda k: mats.get(str(k[2]), str(k[2])),
             "energy": lambda k: ENERGY[k[3]], "time": lambda k: TIME[k[4]], "distance": lambda k: DIST[k[5]],
             "particle and time": lambda k: f"{PART[k[0]]} {TIME[k[4]]}", "particle and distance": lambda k: f"{PART[k[0]]} {DIST[k[5]]}",
             "particle and material": lambda k: f"{PART[k[0]]} {mats.get(str(k[2]), k[2])}"}
    out = {"total_ns": total, "invisible_share": sum(x[2] for x in cells.values()) / total}
    print(f"time of all tracks {total / 1e9:.1f} thread s; in invisible subtrees {out['invisible_share']:.2%}")
    for name, key in names.items():
        inv, vis = defaultdict(float), defaultdict(float)
        for k, x in cells.items():
            inv[key(k)] += x[2]; vis[key(k)] += x[3]
        rows = sorted(inv, key=lambda k: -inv[k])
        out[name] = {k: {"invisible": inv[k] / total, "visible": vis[k] / total} for k in rows}
        print(f"\n{name}: invisible share of all track time (share of that group that is invisible)")
        print("  " + ", ".join(f"{k} {inv[k] / total:.2%} ({inv[k] / max(inv[k] + vis[k], 1e-30):.0%})" for k in rows if inv[k] / total >= 0.002))
    # purity: cells that hold at least min-share of the time, by the share of their time that is invisible
    big = [(k, x) for k, x in cells.items() if (x[2] + x[3]) / total >= a.min_share]
    pure = {}
    for p in (0.9, 0.99, 0.999):
        sel = [x for k, x in cells.items() if x[2] + x[3] > 0 and x[2] / (x[2] + x[3]) >= p and x[0] >= 1000]
        pure[str(p)] = sum(x[2] for x in sel) / total
    out["time_in_cells_by_purity"] = pure
    out["big_cells"] = [{"cell": [PART[k[0]], WHERE[k[1]], mats.get(str(k[2]), k[2]), ENERGY[k[3]], TIME[k[4]], DIST[k[5]]],
                         "share": (x[2] + x[3]) / total, "invisible_fraction": x[2] / (x[2] + x[3])}
                        for k, x in sorted(big, key=lambda kx: -(kx[1][2] + kx[1][3]))]
    print("\ninvisible time in cells (at least 1000 tracks) whose time is invisible to at least 90%, 99%, 99.9%: "
          + ", ".join(f"{v:.2%}" for v in pure.values()))
    print(f"cells with at least {a.min_share:.1%} of all time: {len(big)}, max invisible fraction "
          f"{max((x['invisible_fraction'] for x in out['big_cells']), default=0):.3f}")
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
