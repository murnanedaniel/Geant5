#!/usr/bin/env python3
"""Compare two merged fingerprints (bitwise.py merge) by event number, for pools that split the same events over a
different number of files.

    by_event_number.py <reference.json> <candidate.json> [--json out.json]

bitwise.py keys an event "file index:event number", so it cannot match an event that sits in another file. This is valid only
if no event number repeats inside a pool, and the script stops if one does. Exit status 0 if every event that is
compared is identical and both pools hold the same events.

The event seed is a hash of the index of an event in its input file. If the pools cut the input into files of
different length, give both lengths with --events-per-file: only events with the same index in both cuts have the same
seed, and only these are compared. The script stops unless file i holds the events i x length to (i + 1) x length - 1.
The verdict says how many events were left out; exit status 0 then means that the compared subset is identical.
"""
import argparse
import json
import sys


def by_number(path, per_file=None):
    out = {}
    for k, v in json.load(open(path))["events"].items():
        i, n = (int(x) for x in k.split(":"))
        if per_file and n // per_file != i:
            sys.exit("%s: event number %d is in file %d, not expected with %d events per file" % (path, n, i, per_file))
        if n in out:
            sys.exit("%s: event number %d is in two files" % (path, n))
        out[n] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("--json")
    ap.add_argument("--events-per-file", type=int, nargs=2, metavar=("REF", "CAND"))
    a = ap.parse_args()
    if a.events_per_file and min(a.events_per_file) < 1:
        ap.error("--events-per-file needs positive numbers")
    r, c = (by_number(p, k) for p, k in zip((a.reference, a.candidate), a.events_per_file or (None, None)))
    both = sorted(set(r) & set(c))
    same_events = len(both) == len(r) == len(c)
    skipped = len(both)
    if a.events_per_file:
        both = [n for n in both if n % a.events_per_file[0] == n % a.events_per_file[1]]
    skipped -= len(both)
    diff = [n for n in both if r[n] != c[n]]
    res = {"reference": a.reference, "candidate": a.candidate, "events_per_file": a.events_per_file, "events_compared": len(both),
           "events_skipped_other_seed": skipped, "events_differing": len(diff), "first_differing_events": diff[:10],
           "events_only_in_reference": len(set(r) - set(c)), "events_only_in_candidate": len(set(c) - set(r)),
           "collections_per_event": sorted({len(r[n]) for n in both} | {len(c[n]) for n in both})}
    res["identical"] = bool(both) and not diff and same_events
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    print(json.dumps(res, indent=1))
    print("DIFFERENT" if not res["identical"] else "BIT-IDENTICAL" if not skipped else
          "BIT-IDENTICAL IN THE COMPARED SUBSET: %d of %d events, %d left out" % (len(both), len(r), skipped))
    return 0 if res["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
