#!/usr/bin/env python3
"""Does --late-finish stop every track where its rule says? Reads the counts of bench/jobs/hit_record_node.sh.

    finish_counts.py <counts_visit.txt> <processes> <visit|hit>

The record (Geant5HitRecord.cpp) codes the rule a second time and runs before the action that stops the tracks. Pass (exit code 0), in every process:
no step after the stop by the rule, no track that ends alive before it, and the same number of stopped tracks in the action and in the record.
Every process has to report the rule that was asked for. At least one track has to be kept past the limit in the whole run.
"""
import re
import sys

runs = {}
for line in open(sys.argv[1]):
    name, text = line.rstrip("\n").split("log.txt:", 1)
    runs.setdefault(name, {}).setdefault(text.split()[0], []).append({k: v for k, v in re.findall(r"(\w+)=(\S+)", text)})
rule = {"visit": "1", "hit": "2"}[sys.argv[3]]
kept = steps = stopped = 0
bad = []
for name, r in sorted(runs.items()):
    try:
        (record,), (window,), (finish,) = r["G5_HIT_RECORD_RULE"], r["G5_WINDOW"], r["G5_WINDOW_FINISH"]
    except (KeyError, ValueError):
        bad.append("%s: lines missing" % name)
        continue
    if record["after"] != "0" or record["early"] != "0" or record["stopped"] != window["stopped"] or not record["finish"] == finish["rule"] == rule:
        bad.append("%s: %s %s" % (name, record, window))
    kept, steps, stopped = kept + int(finish["tracks"]), steps + int(finish["steps"]), stopped + int(window["stopped"])
print("\n".join(bad))
ok = not bad and len(runs) == int(sys.argv[2]) and kept > 0
print("%s: %d processes, %d tracks stopped, %d tracks kept past the limit, %d added steps" % ("PASS" if ok else "FAIL", len(runs), stopped, kept, steps))
sys.exit(not ok)
