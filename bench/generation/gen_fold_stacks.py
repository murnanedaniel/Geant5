#!/usr/bin/env python3
"""Folded call stacks of madevent_mintMC from `perf script -F comm,time,ip,sym,dso --ns` of a profile with call stacks.

    perf script ... | gen_fold_stacks.py --lo T --hi T --out stacks.tsv

Only samples of madevent programs in [lo, hi] (perf clock) are kept. Each line of the output: count, subprocess of the
program, and the stack from the root to the sampled function, frames joined by ";". A frame is "<function>@<object>",
with the object cut to its file name; an unresolved function is "[unknown]".
"""
import argparse, collections, re, sys
ap = argparse.ArgumentParser(); ap.add_argument("--lo", type=float, required=True); ap.add_argument("--hi", type=float, required=True)
ap.add_argument("--out", required=True); a = ap.parse_args()
HEAD = re.compile(r"^(\S.*?)\s+(\d+\.\d+):\s*(.*)$")
FRAME = re.compile(r"^\s+([0-9a-f]+)\s+(.*?)\s+\(([^()]*(?:\([^()]*\))?[^()]*)\)\s*$")
SUB = re.compile(r".*/SubProcesses/([^/]+)/")
c = collections.Counter(); n = kept = bad = 0
cur = None
def done(s):
    global kept
    if s is None: return
    comm, t, frames, sub = s
    if not comm.startswith("madevent") or not (a.lo <= t <= a.hi) or not frames: return
    kept += 1
    c[(sub, ";".join(reversed(frames)))] += 1
for l in sys.stdin:
    if not l.strip():
        done(cur); cur = None; continue
    if not l[0].isspace():
        done(cur); m = HEAD.match(l.rstrip("\n"))
        if not m: bad += 1; cur = None; continue
        n += 1; cur = (m.group(1).strip(), float(m.group(2)), [], "?")
        continue
    if cur is None: continue
    m = FRAME.match(l.rstrip("\n"))
    if not m: bad += 1; continue
    sym, dso = m.group(2).strip(), m.group(3)
    sym = re.sub(r"\+0x[0-9a-f]+$", "", sym) or "[unknown]"
    s = SUB.match(dso)
    if s and cur[3] == "?": cur = (cur[0], cur[1], cur[2], s.group(1))
    cur[2].append("%s@%s" % (sym, dso.rsplit("/", 1)[-1]))
done(cur)
with open(a.out, "w") as f:
    f.write("# samples=%d kept=%d unparsed_lines=%d window=%.1f s\n" % (n, kept, bad, a.hi - a.lo))
    for (sub, st), v in c.most_common(): f.write("%d\t%s\t%s\n" % (v, sub, st))
print("samples %d, of madevent in the window %d, unparsed lines %d, distinct stacks %d" % (n, kept, bad, len(c)))
if not kept: sys.exit("no samples of madevent in the window")
