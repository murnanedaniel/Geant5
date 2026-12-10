#!/usr/bin/env python3
"""Compare two merged fingerprints (bitwise.py merge) by event number, for pools that split the same events over a
different number of files.

    by_event_number.py <reference.json> <candidate.json> [--json out.json]

bitwise.py keys an event "file index:event number", so it cannot match an event that sits in another file. This is valid only
if no event number repeats inside a pool, and the script stops if one does. Exit status 0 if every event that is
compared is identical and both pools hold the same events.

The event seed is a hash of the index of an event in its input file. If the pools cut the input into files of
different length, give both lengths with --events-per-file: only events with the same index in both cuts have the same
seed, and only these are compared.
"""
import argparse
import json
import sys


def by_number(path):
    out = {}
    for k, v in json.load(open(path))["events"].items():
        n = int(k.split(":")[1])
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
    r, c = by_number(a.reference), by_number(a.candidate)
    both = sorted(set(r) & set(c))
    same_events = len(both) == len(r) == len(c)
    if a.events_per_file:
        both = [n for n in both if n % a.events_per_file[0] == n % a.events_per_file[1]]
    diff = [n for n in both if r[n] != c[n]]
    res = {"reference": a.reference, "candidate": a.candidate, "events_per_file": a.events_per_file, "events_compared": len(both),
           "events_differing": len(diff), "first_differing_events": diff[:10],
           "events_only_in_reference": len(set(r) - set(c)), "events_only_in_candidate": len(set(c) - set(r)),
           "collections_per_event": sorted({len(r[n]) for n in both} | {len(c[n]) for n in both})}
    res["identical"] = bool(both) and not diff and same_events
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    print(json.dumps(res, indent=1))
    print("BIT-IDENTICAL" if res["identical"] else "DIFFERENT")
    return 0 if res["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
