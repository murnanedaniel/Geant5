#!/usr/bin/env python3
"""In how many sensors and passages was a merged hit made? Matches affected hits with the steps of their track.

    hit_trace.py <hits.json[.gz] of hit_record_check.py> <traces.txt.gz>

The traces hold the G5_TRACE lines of --hit-record-trace, one track per tracker hit, with the number of the hit (from 1) in front. The steps of
a hit are those above 1 keV in its placed volume and its time span. They have to have the number and the energy sum of the hit, or the hit counts as not matched.
Copy numbers from the sensor up to the world name one physical sensor. Exit code 1 if a hit is not matched.
"""
import gzip
import json
import re
import sys

read = lambda f: gzip.open(f, "rt") if f.endswith(".gz") else open(f)
hits = [h for h in json.load(read(sys.argv[1]))["hits"] if h["kind"] == "tracker"]
tracks = {}
for line in read(sys.argv[2]):
    if "G5_TRACE" in line:
        tracks.setdefault(int(line.split()[0]), []).append(dict(re.findall(r"(\w+)=(\S+)", line)))
matched = several = small = 0
for k, h in enumerate(hits, 1):
    steps = tracks.get(k, [])
    found = None
    for volume in {x["id"] for x in steps if x["sensitive"] == "1"}:
        s = [x for x in steps if x["id"] == volume and x["sensitive"] == "1" and float(x["edep_kev"]) > 1
             and float(x["tau_start"]) >= h["tau_start"] - 6e-5 and float(x["tau_end"]) <= h["tau_end"] + 6e-5]
        if len(s) == int(h["n"]) and abs(sum(float(x["edep_kev"]) for x in s) / 1000 - h["e"]) < 1e-5:
            found = s
    if not found:
        print(k, h["name"], "NOT MATCHED")
        continue
    matched += 1
    sensors = {x["copies"] for x in found}
    several += len(sensors) > 1
    number = {int(x["step"]): x for x in steps}
    gaps = [(int(a["step"]), int(b["step"])) for a, b in zip(found, found[1:]) if any(number[i]["id"] != found[0]["id"] for i in range(int(a["step"]), int(b["step"])) if i in number)]
    # the last step in the sensor before each gap: it left without being counted
    left = []
    for a, b in gaps:
        i = a
        while i + 1 in number and number[i + 1]["id"] == found[0]["id"]:
            i += 1
        left.append(float(number[i]["edep_kev"]))
    small += bool(left) and max(left) <= 1
    way = sum((float(found[0][c]) - float(found[-1][c])) ** 2 for c in "xyz") ** 0.5
    print(k, h["name"], "pdg", int(h["pdg"]), h["what"], "steps %d of %d" % (h["n_cut"], h["n"]), "sensors", len(sensors), "passages", len(gaps) + 1,
          "energy of the leaving steps (keV)", left, "first to last step %.0f mm" % way, "retarded time %.2f to %.2f ns" % (h["tau_start"], h["tau_end"]))
print("%d of %d hits matched; %d with more than one passage, each left in a step of at most 1 keV; %d in more than one physical sensor" % (matched, len(hits), small, several))
sys.exit(matched != len(hits))
