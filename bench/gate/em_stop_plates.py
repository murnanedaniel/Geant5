#!/usr/bin/env python3
"""Check of --em-stop calo with the absorber plate regions of --em-settings (stack/ddsim_golden.py, calo_regions).

    em_stop_plates.py <bench.json of a run with --em-stop calo --profile-steps> [--log log.txt]

With --em-stop calo every e-, e+ and photon is stopped where it enters a calorimeter region, or before its first step if it
is born inside one, so the step profiler should count no step of these particles in a calorimeter volume, the absorber
plates included. Exit 0 if there is none, 1 otherwise. With --log, the G5_EM_BANK line must list 6 regions when the log
shows the plate regions (G5_EM_SETTINGS region=...).
"""
import argparse
import json
import re
import sys

EM = {"e-", "e+", "gamma"}


def em_steps_in_calo(bench):
    """Steps of e-, e+ and photons per calorimeter volume class 'subdetector|material', from the step cells."""
    cols = bench["step_cells_columns"]
    ir, ip, isteps = cols.index("region"), cols.index("particle"), cols.index("steps")
    out = {}
    for row in bench["step_cells"]:
        region, particle = bench["regions"][row[ir]], bench["particles"][row[ip]]
        if particle not in EM:
            continue
        top = region.split("|")[0]
        if not re.search(r"(ECal|HCal)(Barrel|Endcap)", top):
            continue
        key = re.sub(r"_\d+(#\d+)?$", "", top.split("!")[-1]).replace("_endcap", "") + "|" + "|".join(region.split("|")[1:2])
        out[key] = out.get(key, 0) + row[isteps]
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("bench_json"); ap.add_argument("--log"); a = ap.parse_args()
    steps = em_steps_in_calo(json.load(open(a.bench_json)))
    bad = []
    for k, v in sorted(steps.items()):
        print("EM steps in %-40s %d" % (k, v))
        bad.append(k)
    if a.log:
        text = open(a.log).read()
        plates = len(re.findall(r"G5_EM_SETTINGS region=G5Absorber", text))
        m = re.search(r"G5_EM_BANK regions=(\d+)", text)
        if not m or int(m.group(1)) != 4 + (2 if plates else 0):
            bad.append("regions of the bank: %s with %d plate regions" % (m.group(1) if m else "none", plates))
            print(bad[-1])
    print("em-stop calo: %s" % ("no EM step in a calorimeter volume" if not bad else "EM steps in %d calorimeter volume classes" % len(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
