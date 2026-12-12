#!/usr/bin/env python3
"""Rewrite a podio file with every event once, in the order of the event numbers.

    unique_events.py <in.root> [<in.root> ...] <out.root>

The serial run manager of the DD4hep in use stores every event twice, and a threaded run stores
events in completion order. The stages after Geant4 number events by entry, so two files are
comparable downstream only if they hold the same entries in the same order. The first copy of
an event is kept (as in bench/gate/bitwise.py); the other categories are copied as they are.

Several inputs are the closed chunks of one process (docs/benchmarks/chunked_output.md). Their events are merged in the order
of the event numbers, which must then be consecutive with each event once; the other categories are copied from the first input only.
"""
import sys

from podio.root_io import Reader, Writer


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    srcs, dst = sys.argv[1:-1], sys.argv[-1]
    reader = Reader(srcs if len(srcs) > 1 else srcs[0])
    writer = Writer(dst)
    first = {}
    events = reader.get("events")
    for i, frame in enumerate(events):
        n = int(frame.get("EventHeader")[0].getEventNumber())
        first.setdefault(n, i)
    if len(srcs) > 1 and (len(first) != len(events) or max(first) - min(first) + 1 != len(first)):
        sys.exit("%s: %d entries, %d event numbers from %d to %d: chunks must hold consecutive events, each once"
                 % (dst, len(events), len(first), min(first), max(first)))
    for n in sorted(first):
        writer.write_frame(events[first[n]], "events")
    meta = Reader(srcs[0])
    for cat in meta.categories:
        if cat == "events":
            continue
        for frame in meta.get(cat):
            writer.write_frame(frame, cat)
    writer._writer.finish()
    print("%s: %d events of %d entries, events %d-%d" % (dst, len(first), len(events), min(first), max(first)))


if __name__ == "__main__":
    main()
