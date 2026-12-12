#!/usr/bin/env python3
"""Cases for calo_regions of stack/ddsim_golden.py, and for the set-up checks of em_stop_plates.py on made-up inputs."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "stack"))
sys.path.insert(0, HERE)
from ddsim_golden import calo_regions  # noqa: E402
from em_stop_plates import log_problems, profile_problems  # noqa: E402

# spelled out here, not taken from ddsim_golden, so that a typo there fails
FOUR = ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"]
SIX = FOUR + ["G5AbsorberECal", "G5AbsorberHCal"]

PLATES = ("G5_EM_SETTINGS region=G5AbsorberECal material=TungstenDens24 plates=96 from=ECalBarrelRegion,ECalEndcapRegion\n"
          "G5_EM_SETTINGS region=G5AbsorberHCal material=Steel235 plates=72 from=HCalBarrelRegion,HCalEndcapRegion\n")
BANK = "G5_EM_BANK regions=%d retarded_ns=0 born=1 entered=1 found_inside=%d late_not_written=0 no_owner=0\n"
RESOLVED = "G5_EM_BANK resolved_regions=%s\n"
# labels of the step profiler for the four plate classes, as in a real run (results/em-stop-plates-2026-12-11)
PLATE_LABELS = ["AV_3134!ECal_3#3!ECalBarrel_0#0|TungstenDens24|passive", "AV_3134!ECal_3#3!ECalEndcap_endcap_1#1|TungstenDens24|passive",
                "AV_3135!HCal_4#4!HCalBarrel_0#0|Steel235|passive", "AV_3135!HCal_4#4!HCalEndcap_endcap_0#0|Steel235|passive"]


def bench(profile=True, events=2, cells=True, particle="neutron", labels=None):
    if labels is None:
        labels = PLATE_LABELS
    regions = labels + ["world_volume_1|Air|passive"]
    rows = [[i, 0 if particle == "neutron" else 1, 0, 0, 10] for i in range(len(labels))] + [[len(labels), 1, 0, 0, 5]]
    return {"step_profile": profile, "n_events": events, "regions": regions, "particles": ["neutron", "e-"],
            "step_cells_columns": ["region", "particle", "process", "energy_bin", "steps"], "step_cells": rows if cells else []}


def with_em_in_deep_label():
    """the plates with neutron steps, and e- steps in a plate whose label has one more path component"""
    b = bench()
    b["regions"].append("AV_3134!ECal_3#3!ECalBarrel_0#0!plate_0|TungstenDens24|passive")
    b["step_cells"].append([len(b["regions"]) - 1, 1, 0, 0, 7])
    return b


def main():
    wrong = []
    for text, want in ((None, FOUR), ("", FOUR), ("print", FOUR), ("deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3", SIX),
                       ("emin=0.3,born=1", SIX), ("apply=0", SIX)):
        got = calo_regions(text)
        if got != want or len(set(got)) != len(got):
            wrong.append("calo_regions(%r)" % text)
    log_cases = [
        ("six, as asked", PLATES + RESOLVED % ",".join(SIX) + BANK % (6, 0), True, True),
        ("four, as asked", RESOLVED % ",".join(FOUR) + BANK % (4, 0), False, True),
        ("plates made, bank has four", PLATES + RESOLVED % ",".join(FOUR) + BANK % (4, 0), True, False),
        ("plates asked, none announced", RESOLVED % ",".join(SIX) + BANK % (6, 0), True, False),
        ("one plate region announced", PLATES.splitlines()[0] + "\n" + RESOLVED % ",".join(SIX) + BANK % (6, 0), True, False),
        ("no resolved line", PLATES + BANK % (6, 0), True, False),
        ("found inside", PLATES + RESOLVED % ",".join(SIX) + BANK % (6, 3), True, False),
        ("no summary", PLATES + RESOLVED % ",".join(SIX), True, False),
        ("plates exist, --plates no", PLATES + RESOLVED % ",".join(FOUR) + BANK % (4, 0), False, False),
        ("six resolved, summary says four", PLATES + RESOLVED % ",".join(SIX) + BANK % (4, 0), True, False),
        ("a second summary with four", PLATES + RESOLVED % ",".join(SIX) + BANK % (6, 0) + BANK % (4, 0), True, False),
        ("plate material announced twice, wrong one first",
         PLATES.splitlines()[0].replace("TungstenDens24", "Steel235") + "\n" + PLATES + RESOLVED % ",".join(SIX) + BANK % (6, 0), True, False),
        ("plate material announced twice, wrong one last",
         PLATES + PLATES.splitlines()[0].replace("TungstenDens24", "Steel235") + "\n" + RESOLVED % ",".join(SIX) + BANK % (6, 0), True, False),
    ]
    for name, text, plates, ok in log_cases:
        if (not log_problems(text, plates)) != ok:
            wrong.append("log: " + name)
    prof_cases = [("profile on", bench(), True), ("profile off", bench(profile=False), False), ("no event", bench(events=0), False),
                  ("no cells", bench(cells=False), False), ("only EM in calo", bench(particle="e-"), False),
                  ("one plate class not recognised", bench(labels=PLATE_LABELS[:3] + ["AV_3135!HCal_4#4!Other_0#0|Steel235|passive"]), False)]
    for name, b, ok in prof_cases:
        if (not profile_problems(b, plates=True)[0]) != ok:
            wrong.append("profile: " + name)
    if profile_problems(bench(particle="e-"))[1].get("ECalBarrel|TungstenDens24") != 10:
        wrong.append("profile: EM step counted")
    if profile_problems(with_em_in_deep_label(), plates=True)[1].get("ECalBarrel|TungstenDens24") != 7:
        wrong.append("profile: EM step under a deeper label")
    n = 6 + len(log_cases) + len(prof_cases) + 2
    print("%d cases, wrong: %s" % (n, ", ".join(wrong) or "none"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
