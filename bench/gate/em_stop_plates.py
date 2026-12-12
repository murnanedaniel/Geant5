#!/usr/bin/env python3
"""Check of --em-stop calo with the absorber plate regions of --em-settings (stack/ddsim_golden.py, calo_regions).

    em_stop_plates.py <bench.json> <log.txt> --plates yes|no

The run must have --em-stop calo and --profile-steps. With --em-stop calo every e-, e+ and photon is stopped where it enters a
calorimeter region, or before its first step if it is born inside one, so the step profiler should count no step of these
particles in a calorimeter volume, the absorber plates included. The check fails if
  - the step profile is off or empty, no event was made, or no calorimeter volume has steps of other particles (then the
    volume names were not recognised and the first test would pass on nothing);
  - any e-, e+ or photon step is in a calorimeter volume;
  - the log does not match the configuration asked with --plates: with yes, both plate regions announced with their material
    and a positive number of plates, and the bank resolved exactly the six calorimeter regions; with no, no plate region and
    the four regions;
  - a G5_EM_BANK summary is missing or has found_inside other than 0.
Exit 0 if all hold, 1 otherwise. Electrons dropped when made (--em-settings born_*, deep_*, emin) are killed before the bank
sees them: they have no step and no bank record, and this check does not cover them.
"""
import argparse
import json
import re
import sys

EM = {"e-", "e+", "gamma"}
CALO = re.compile(r"(ECal|HCal)(Barrel|Endcap)")
FOUR = ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"]
PLATES = {"G5AbsorberECal": "TungstenDens24", "G5AbsorberHCal": "Steel235"}


def volume_class(region):
    """'AV_3134!ECal_3#3!ECalEndcap_endcap_1#1|TungstenDens24|passive' -> 'ECalEndcap|TungstenDens24', None outside the calorimeters."""
    parts = region.split("|")
    top = parts[0].split("!")[-1]
    m = CALO.match(top)
    return m.group(0) + "|" + (parts[1] if len(parts) > 1 else "") if m else None


def profile_problems(bench):
    """(problems, EM steps per calorimeter volume class, steps of other particles in calorimeter volumes)."""
    problems = []
    if bench.get("step_profile") is not True:
        problems.append("step profile off")
    if not bench.get("n_events"):
        problems.append("no event")
    if not bench.get("step_cells"):
        problems.append("no step cells")
    em, other = {}, 0
    if bench.get("step_cells"):
        cols = bench["step_cells_columns"]
        ir, ip, isteps = cols.index("region"), cols.index("particle"), cols.index("steps")
        for row in bench["step_cells"]:
            k = volume_class(bench["regions"][row[ir]])
            if k is None:
                continue
            if bench["particles"][row[ip]] in EM:
                em[k] = em.get(k, 0) + row[isteps]
            else:
                other += row[isteps]
        if not other:
            problems.append("no step of any other particle in a calorimeter volume: volume names not recognised")
    return problems, em, other


def log_problems(text, plates):
    problems = []
    announced = {r: m for r, m, _ in re.findall(r"G5_EM_SETTINGS region=(G5Absorber\w+) material=(\S+) plates=([1-9]\d*)", text)}
    resolved = re.findall(r"G5_EM_BANK resolved_regions=(\S+)", text)
    want = FOUR + (sorted(PLATES) if plates else [])
    if plates and announced != PLATES:
        problems.append("plate regions announced: %s" % announced)
    if not plates and re.search(r"G5_EM_SETTINGS region=G5Absorber", text):
        problems.append("plate regions exist but --plates no")
    if not resolved or any(sorted(r.split(",")) != sorted(want) for r in resolved):
        problems.append("bank regions resolved: %s, expected %s" % (resolved, ",".join(want)))
    summaries = re.findall(r"G5_EM_BANK regions=\d+ .*found_inside=(\d+)", text)
    if not summaries:
        problems.append("no G5_EM_BANK summary")
    if any(int(f) for f in summaries):
        problems.append("found_inside not 0: %s" % summaries)
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bench_json"); ap.add_argument("log"); ap.add_argument("--plates", choices=["yes", "no"], required=True)
    a = ap.parse_args()
    setup, em, other = profile_problems(json.load(open(a.bench_json)))
    setup += log_problems(open(a.log).read(), a.plates == "yes")
    for k, v in sorted(em.items()):
        print("EM steps in %-40s %d" % (k, v))
    print("steps of other particles in calorimeter volumes: %d" % other)
    for p in setup:
        print("set-up problem: " + p)
    print("em-stop calo: %d calorimeter volume classes with EM steps, %d set-up problems" % (len(em), len(setup)))
    sys.exit(1 if em or setup else 0)


if __name__ == "__main__":
    main()
