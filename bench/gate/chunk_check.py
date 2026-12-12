#!/usr/bin/env python3
"""Check the closed EDM4hep chunks of one worker (docs/benchmarks/chunked_output.md).

    chunk_check.py <worker dir> <events per chunk> [--events N] [--closed-only]

The worker log (log.txt) names every closed chunk in a line "G5_CHUNK closed file=<path> events=<n>". For each closed chunk:
podio reads it, it holds the events the line names, its frame "metadata" has a cell ID encoding for every hit collection of its events,
and it has a frame "runs". Every chunk but the last has exactly the events per chunk. No event number is in two chunks.
--events N: the chunks hold N events in all, and every chunk file in the directory is closed (a finished run).
--closed-only: files that no line names are allowed (a killed run); only the closed ones are checked.
Prints one line per chunk and a last line "CHUNKS GOOD: ..." or "CHUNKS BAD: ...". Exit status 0 if good.
"""
import argparse
import glob
import os
import re
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wdir")
    ap.add_argument("per_chunk", type=int)
    ap.add_argument("--events", type=int)
    ap.add_argument("--closed-only", action="store_true")
    a = ap.parse_args()
    from podio.root_io import Reader
    closed = []
    for line in open(os.path.join(a.wdir, "log.txt"), errors="replace"):
        m = re.search(r"G5_CHUNK closed file=(\S+) events=(\d+)", line)
        if m:
            closed.append((os.path.basename(m.group(1)), int(m.group(2))))
    bad, seen, total = [], {}, 0
    names = [c for c, _ in closed]
    if len(set(names)) != len(names):
        bad.append("a chunk is named twice in the log")
    present = sorted(os.path.basename(p) for p in glob.glob(os.path.join(a.wdir, "edm4hep.chunk[0-9][0-9][0-9][0-9].root")))
    if not a.closed_only and present != sorted(names):
        bad.append("files %s, closed %s" % (present, sorted(names)))
    for k, (name, n) in enumerate(closed):
        if name != "edm4hep.chunk%04d.root" % k:
            bad.append("chunk %d is %s" % (k, name))
        if n != a.per_chunk and (k != len(closed) - 1 or a.closed_only):
            bad.append("%s: %d events, not %d" % (name, n, a.per_chunk))
        try:
            r = Reader(os.path.join(a.wdir, name))
            events = r.get("events")
            got = len(events)
            nums, colls = [], set()
            for i in range(got):
                ev = events[i]
                nums.append(int(ev.get("EventHeader")[0].getEventNumber()))
                colls |= {c for c in ev.getAvailableCollections() if not c.endswith("Contributions") and c not in ("EventHeader", "MCParticles")}
            enc = set()
            for fr in r.get("metadata"):
                enc |= {p.split("__")[0] for p in fr.parameters if p.endswith("__CellIDEncoding")}
            runs = len(r.get("runs")) if "runs" in r.categories else 0
        except Exception as e:
            bad.append("%s: %s %s" % (name, type(e).__name__, str(e)[:150]))
            continue
        total += got
        missing = sorted(colls - enc)
        for x in nums:
            if x in seen:
                bad.append("event %d in %s and %s" % (x, seen[x], name))
            seen[x] = name
        if got != n:
            bad.append("%s: %d events read, %d written" % (name, got, n))
        if missing:
            bad.append("%s: no cell ID encoding for %s" % (name, ", ".join(missing)))
        if runs < 1:
            bad.append("%s: no frame runs" % name)
        print("%s events=%d encodings=%d runs=%d first=%s" % (name, got, len(enc), runs, min(nums) if nums else None))
    if a.events is not None and total != a.events:
        bad.append("%d events in the chunks, not %d" % (total, a.events))
    if not closed:
        bad.append("no closed chunk")
    print(("CHUNKS BAD: " + "; ".join(bad[:5])) if bad else "CHUNKS GOOD: %d closed chunks, %d events, no event twice" % (len(closed), total))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
