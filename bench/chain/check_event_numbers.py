#!/usr/bin/env python3
"""Check the event numbers of the rewritten inputs of an order-chain check (bench/jobs/order_chain.sh).

    check_event_numbers.py <scratch order_chain dir>     (in the image: uproot)

Run w of each arm must hold events 8w to 8w+7, once each, in order. Used afterwards on job 62927008, whose
rewrite log did not yet print the event range.
"""
import sys, glob, uproot
bad = 0
for arm in ("ref", "cand"):
    for w in range(32):
        f = "%s/%s/runs/%d/edm4hep.root" % (sys.argv[1], arm, w)
        ev = uproot.open(f)["events"]["EventHeader/EventHeader.eventNumber"].array(library="np")
        ids = [int(x[0]) for x in ev]
        if ids != list(range(8 * w, 8 * w + 8)):
            bad += 1; print(arm, w, ids)
print("bad", bad)
