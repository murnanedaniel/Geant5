#!/usr/bin/env python3
"""Fold `perf script` output of one packed stage after Geant4 into counts per call stack.

  perf script -i D --symfs S --ns --no-inline -F comm,pid,tid,time,ip,sym,dso --time A,B | fold_chain.py part OUT.pkl
  fold_chain.py merge <loop regex> <out.tsv.gz> PART.pkl ...

Every sample gets a phase from the process it belongs to: `init` before the first sample of the process whose stack
has a frame that matches the loop regex, `final` after the last one, `loop` between them, and `none` for a process
without such a sample. A row is: count, phase, process name, stack (outermost frame first, <function>@<library>).
Host python is 3.6: keep this file 3.6-clean.
"""
import collections
import gzip
import os
import pickle
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calltree  # noqa: E402

CLONE = re.compile(r"\.(lto_priv|part|constprop|isra|cold|localalias)(\.\d+)?")
HEAD = re.compile(r"^\s*(\S.*?)\s+(\d+)/(\d+)\s+(\d+)\.(\d+):\s*$")
FRAME = re.compile(r"^\s+([0-9a-f]+)\s+(.*)\s+\((.*)\)\s*$")


def samples(stream):
    """Yield (comm, pid, time in ns, [(symbol, library), ...] innermost first)."""
    cur = None
    for line in stream:
        m = HEAD.match(line)
        if m:
            if cur:
                yield cur
            cur = (m.group(1), int(m.group(2)), int(m.group(4)) * 10 ** 9 + int(m.group(5).ljust(9, "0")[:9]), [])
            continue
        m = FRAME.match(line)
        if m and cur and not (len(m.group(1)) == 16 and m.group(1)[0] == "f"):
            cur[3].append((m.group(2), m.group(3)))
    if cur:
        yield cur


def part(out):
    ids, rows, names, empty = {}, [], {}, 0
    for comm, pid, t, frames in samples(sys.stdin):
        if not frames:
            empty += 1
            continue
        st = []
        for key in reversed(frames):
            v = names.get(key)
            if v is None:
                fn = "[unknown]" if key[0] == "[unknown]" else CLONE.sub("", calltree.strip_args(key[0]))
                v = names[key] = (fn + "@" + calltree.short_dso(key[1])).replace("\t", " ").replace(";", ",")
            st.append(v)
        rows.append((pid, t, comm, ids.setdefault(";".join(st), len(ids))))
    with open(out, "wb") as f:
        pickle.dump((list(ids), rows, empty), f)
    print("part %s: %d samples, %d without frames" % (os.path.basename(out), len(rows), empty))


def merge(rx, out, parts):
    loop = re.compile(rx)
    ids, rows, empty = {}, [], 0
    for p in parts:
        with open(p, "rb") as f:
            names, r, e = pickle.load(f)
        new = [ids.setdefault(n, len(ids)) for n in names]
        rows += [(pid, t, comm, new[i]) for pid, t, comm, i in r]
        empty += e
    stacks = list(ids)
    inloop = [bool(loop.search(s)) for s in stacks]
    first, last = {}, {}
    for pid, t, _, i in rows:
        if inloop[i]:
            first[pid] = min(t, first.get(pid, t))
            last[pid] = max(t, last.get(pid, t))
    c = collections.Counter()
    for pid, t, comm, i in rows:
        ph = "none" if pid not in first else "init" if t < first[pid] else "final" if t > last[pid] else "loop"
        c[(ph, comm, i)] += 1
    with gzip.open(out, "wt") as f:
        f.write("# samples=%d without_frames=%d processes=%d with_loop=%d loop_regex=%s\n"
                % (len(rows), empty, len(set(r[0] for r in rows)), len(first), rx))
        for (ph, comm, i), n in c.most_common():
            f.write("%d\t%s\t%s\t%s\n" % (n, ph, comm, stacks[i]))
    by = collections.Counter()
    for (ph, _, _), n in c.items():
        by[ph] += n
    print("%s: %d samples, %s, %d processes with a loop, %d without frames"
          % (os.path.basename(out), len(rows), dict(by), len(first), empty))
    if not rows:
        sys.exit("no samples")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "part":
        part(sys.argv[2])
    elif len(sys.argv) > 4 and sys.argv[1] == "merge":
        merge(sys.argv[2], sys.argv[3], sys.argv[4:])
    else:
        sys.exit(__doc__)
