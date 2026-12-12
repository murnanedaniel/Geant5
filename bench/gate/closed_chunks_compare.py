#!/usr/bin/env python3
"""Compare the closed chunks of a killed run with the run that wasn't killed, by event number.

    closed_chunks_compare.py <reference fingerprint> <fingerprint of the closed chunks>      (bitwise.py merge, .json or .json.gz)

Exit status 0 if the closed chunks hold at least one event, no event twice, and every event is in the reference and identical to it.
"""
import gzip
import json
import sys


def events(path):
    f = json.load(gzip.open(path) if path.endswith(".gz") else open(path))
    out = {}
    for k, v in f["events"].items():
        n = k.split(":")[1]
        if n in out:
            sys.exit("event %s twice in %s" % (n, path))
        out[n] = v
    return out


ref, got = events(sys.argv[1]), events(sys.argv[2])
diff = [k for k in got if ref.get(k) != got[k]]
print("closed chunks: %d events, %d differ from the reference, %d not in it" % (len(got), len(diff), sum(k not in ref for k in got)))
sys.exit(1 if diff or not got else 0)
