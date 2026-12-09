#!/usr/bin/env python3
"""Rewrite a podio file with every event once, in the order of the event numbers.

    unique_events.py <in.root> <out.root>

The serial run manager of the DD4hep in use stores every event twice, and a threaded run stores
events in completion order. The stages after Geant4 number events by entry, so two files are
comparable downstream only if they hold the same entries in the same order. The first copy of
an event is kept (as in bench/gate/bitwise.py); the other categories are copied as they are.
"""
import sys

from podio.root_io import Reader, Writer


def main():
    src, dst = sys.argv[1], sys.argv[2]
    reader = Reader(src)
    writer = Writer(dst)
    first = {}
    for i, frame in enumerate(reader.get("events")):
        n = int(frame.get("EventHeader")[0].getEventNumber())
        first.setdefault(n, i)
    events = reader.get("events")
    for n in sorted(first):
        writer.write_frame(events[first[n]], "events")
    for cat in reader.categories:
        if cat == "events":
            continue
        for frame in reader.get(cat):
            writer.write_frame(frame, cat)
    writer._writer.finish()
    print("%s: %d events of %d entries, events %d-%d" % (dst, len(first), len(events), min(first), max(first)))


if __name__ == "__main__":
    main()
