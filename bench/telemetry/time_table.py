#!/usr/bin/env python3
"""Stepping time by global time and kinetic energy, from plugin files made with --profile-time
(the time table of bench/plugin: region, particle, time bin, energy bin).

  python3 bench/telemetry/time_table.py plugin_profile_x/w*.json --csv time_table.csv [--particle neutron]

Shares are of the time seen by the stepping action, summed over the workers. The CSV holds one row per
subdetector, particle group, time bin and energy bin. The printed table is for one particle group:
share of the stepping time per time bin, split by calorimeter and by energy, and the energy deposited
by all particles from each time bin on.
"""
import argparse
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import costmap as cm  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--csv")
    ap.add_argument("--particle", default="neutron", help="particle group of the printed table")
    a = ap.parse_args()
    cells = collections.defaultdict(lambda: [0, 0.0, 0.0])
    total_s = 0.0
    events = 0
    tbins = ebins = None
    for p in a.files:
        with open(p) as f:
            d = json.load(f)
        if "time_cells" not in d:
            sys.exit("%s has no time table (run with --profile-time)" % p)
        tps = d["ticks_per_second"]
        if not tps:
            sys.exit("%s has no tick calibration" % p)
        if tbins is None:
            tbins, ebins = d["time_bins"], d["energy_bins"]
        elif (tbins, ebins) != (d["time_bins"], d["energy_bins"]):
            sys.exit("%s has other bins" % p)
        events += d["n_events"]
        regions, particles = d["regions"], d["particles"]
        for r, pa, tb, eb, steps, ticks, _length, edep in d["time_cells"]:
            c = cells[(cm.subdetector(regions[r]), cm.particle_group(particles[pa]), tb, eb)]
            c[0] += steps
            c[1] += ticks / tps
            c[2] += edep
            total_s += ticks / tps
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["subdetector", "particle", "time_bin", "energy_bin", "steps", "seconds", "share_of_time", "edep_mev"])
            for (sd, pg, tb, eb), (steps, sec, edep) in sorted(cells.items()):
                w.writerow([sd, pg, tbins[tb], ebins[eb], steps, "%.4f" % sec, "%.6f" % (sec / total_s), "%.6g" % edep])
    print("%d events, %.2f s of stepping time per event" % (events, total_s / events))

    def share(pred):
        return sum(v[1] for k, v in cells.items() if pred(k)) / total_s

    groups = [("ECal", lambda s: s.startswith("ECal")), ("HCal", lambda s: s.startswith("HCal")),
              ("other", lambda s: not s.startswith(("ECal", "HCal")))]
    edep_all = sum(v[2] for v in cells.values())
    print("%s: %.2f%% of the stepping time" % (a.particle, 100 * share(lambda k: k[1] == a.particle)))
    print("| Global time | Share | ECal | HCal | elsewhere | below 1 MeV | 1 MeV and above | deposit of all particles from here on |")
    print("|---|---|---|---|---|---|---|---|")
    mev = ebins.index("1-10MeV")
    for i, t in enumerate(tbins):
        row = share(lambda k: k[1] == a.particle and k[2] == i)
        later = sum(v[2] for k, v in cells.items() if k[2] >= i) / edep_all
        if row == 0 and later == 0:
            continue
        parts = [share(lambda k, g=g: k[1] == a.particle and k[2] == i and g(k[0])) for _, g in groups]
        lo = share(lambda k: k[1] == a.particle and k[2] == i and k[3] < mev)
        print("| %s | %.2f%% | %.2f%% | %.2f%% | %.2f%% | %.2f%% | %.2f%% | %.4f%% |"
              % (t, 100 * row, 100 * parts[0], 100 * parts[1], 100 * parts[2], 100 * lo, 100 * (row - lo), 100 * later))


if __name__ == "__main__":
    main()
