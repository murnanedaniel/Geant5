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
    the four regions; a plate region announced twice with different materials;
  - a G5_EM_BANK summary is missing, or one of them has another number of regions or found_inside other than 0.
  - with --plates yes, one of the four plate classes (ECal barrel and endcap tungsten, HCal barrel and endcap steel) has no step
    of other particles: then its volume names were not recognised.
Exit 0 if all hold, 1 otherwise. Electrons dropped when made (--em-settings born_*, deep_*, or emin with born=1) are killed before
the bank sees them: they have no step and no bank record, and this check does not cover them.
"""
import argparse
import json
import re
import sys

EM = {"e-", "e+", "gamma"}
CALO = re.compile(r"(ECal|HCal)(Barrel|Endcap)")
PLATE_CLASSES = ["ECalBarrel|TungstenDens24", "ECalEndcap|TungstenDens24", "HCalBarrel|Steel235", "HCalEndcap|Steel235"]
FOUR = ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"]
PLATES = {"G5AbsorberECal": "TungstenDens24", "G5AbsorberHCal": "Steel235"}


def volume_class(region):
    """'AV_3134!ECal_3#3!ECalEndcap_endcap_1#1|TungstenDens24|passive' -> 'ECalEndcap|TungstenDens24', None outside the calorimeters."""
    parts = region.split("|")
    for comp in parts[0].split("!"):   # any component of the path, so that a deeper label still counts
        m = CALO.match(comp)
        if m:
            return m.group(0) + "|" + (parts[1] if len(parts) > 1 else "")
    return None


def profile_problems(bench, plates=False):
    """(problems, EM steps per calorimeter volume class, steps of other particles in calorimeter volumes)."""
    problems = []
    if bench.get("step_profile") is not True:
        problems.append("step profile off")
    if not bench.get("n_events"):
        problems.append("no event")
    if not bench.get("step_cells"):
        problems.append("no step cells")
    em, other, other_by = {}, 0, {}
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
                other_by[k] = other_by.get(k, 0) + row[isteps]
        if not other:
            problems.append("no step of any other particle in a calorimeter volume: volume names not recognised")
        if plates:
            missing = [k for k in PLATE_CLASSES if not other_by.get(k)]
            if missing:
                problems.append("no step of other particles in %s: volume names not recognised" % ", ".join(missing))
    return problems, em, other


def log_problems(text, plates):
    problems = []
    announced = {}
    for r, m, _ in re.findall(r"G5_EM_SETTINGS region=(G5Absorber\w+) material=(\S+) plates=([1-9]\d*)", text):
        if announced.setdefault(r, m) != m:
            problems.append("plate region %s announced with two materials" % r)
    resolved = re.findall(r"G5_EM_BANK resolved_regions=(\S+)", text)
    want = FOUR + (sorted(PLATES) if plates else [])
    if plates and announced != PLATES:
        problems.append("plate regions announced: %s" % announced)
    if not plates and re.search(r"G5_EM_SETTINGS region=G5Absorber", text):
        problems.append("plate regions exist but --plates no")
    if not resolved or any(sorted(r.split(",")) != sorted(want) for r in resolved):
        problems.append("bank regions resolved: %s, expected %s" % (resolved, ",".join(want)))
    summaries = re.findall(r"G5_EM_BANK regions=(\d+) .*found_inside=(\d+)", text)
    if not summaries:
        problems.append("no G5_EM_BANK summary")
    if any(int(n) != len(want) for n, _ in summaries):
        problems.append("bank summaries with another number of regions: %s" % [n for n, _ in summaries])
    if any(int(f) for _, f in summaries):
        problems.append("found_inside not 0: %s" % [f for _, f in summaries])
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bench_json"); ap.add_argument("log"); ap.add_argument("--plates", choices=["yes", "no"], required=True)
    a = ap.parse_args()
    setup, em, other = profile_problems(json.load(open(a.bench_json)), a.plates == "yes")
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
