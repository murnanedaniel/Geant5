#!/usr/bin/env python3
"""Expands perf stacks with the inline frames of a matched debug build (docs/benchmarks/bertini_capture.md).

  perf script -i DATA -F ip,sym,dso,dsoff | inline_stacks.py [--lines] DEBUG_LIB_DIR > stacks.txt

Frames in a libG4*.so are looked up with `addr2line -i -f -C` in the library of the same name in DEBUG_LIB_DIR, whose code
sections are byte-identical to the profiled one (bench/jobs/cascade_debug_build.sh checks this). A caller frame is looked up
at its return address minus 1. Output: one frame per line, leaf first, a blank line between samples; frames of other
libraries keep perf's symbol. With --lines each resolved frame also carries its source position, " @ file:line" after the
library (for the leaf the line that ran, for the frames above it the line of the call); bound.py reads such files unchanged.
"""
import os, re, subprocess, sys

FRAME = re.compile(r"^\s*([0-9a-f]+)\s+(.*)\s+\((.*)\+0x([0-9a-f]+)\)\s*$")
FRAME_NOOFF = re.compile(r"^\s*([0-9a-f]+)\s+(.*)\s+\((.*)\)\s*$")


def load_bias(lib):
    """File offset to virtual address, from the LOAD segments."""
    out = subprocess.run(["readelf", "-lW", lib], stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
    segs = []
    for l in out.splitlines():
        p = l.split()
        if p and p[0] == "LOAD":
            off, vaddr, filesz = int(p[1], 16), int(p[2], 16), int(p[5], 16)
            segs.append((off, off + filesz, vaddr - off))
    return segs


def main():
    args = sys.argv[1:]
    lines_out = "--lines" in args
    dbg = [a for a in args if a != "--lines"][0]
    samples, cur = [], []
    want = {}  # lib -> set of vaddrs
    for line in sys.stdin:
        if not line.strip():
            if cur:
                samples.append(cur)
                cur = []
            continue
        m = FRAME.match(line)
        if m:
            ip, sym, dso, off = m.group(1), m.group(2), m.group(3), int(m.group(4), 16)
        else:
            m = FRAME_NOOFF.match(line)
            if not m:
                continue
            ip, sym, dso, off = m.group(1), m.group(2), m.group(3), None
        cur.append([sym, dso, off])
    if cur:
        samples.append(cur)
    bias = {}
    for s in samples:
        for k, (sym, dso, off) in enumerate(s):
            base = os.path.basename(dso)
            if off is None or not (base.startswith("libG4") and base.endswith(".so")):
                continue
            lib = os.path.join(dbg, base)
            if lib not in bias:
                bias[lib] = load_bias(lib) if os.path.exists(lib) else None
            if bias[lib] is None:
                continue
            o = off - (1 if k > 0 else 0)
            seg = next((b for a, e, b in bias[lib] if a <= o < e), None)
            if seg is None:
                continue
            s[k].append(o + seg)
            want.setdefault(lib, set()).add(o + seg)
    table = {}
    for lib, addrs in want.items():
        addrs = sorted(addrs)
        p = subprocess.run(["addr2line", "-i", "-f", "-C", "-e", lib, "-a"], input="\n".join("0x%x" % a for a in addrs) + "\n",
                           stdout=subprocess.PIPE, universal_newlines=True)
        cur_a, names = None, []
        lines = p.stdout.splitlines()
        i = 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("0x"):
                if cur_a is not None:
                    table[(lib, cur_a)] = names
                cur_a, names = int(l, 16), []
                i += 1
                continue
            pos = lines[i + 1] if i + 1 < len(lines) else "??:0"
            names.append((l, pos))   # function, then file:line
            i += 2
        if cur_a is not None:
            table[(lib, cur_a)] = names
    w = sys.stdout.write
    for s in samples:
        for f in s:
            sym, dso = f[0], f[1]
            names = table.get((os.path.join(dbg, os.path.basename(dso)), f[3])) if len(f) > 3 else None
            if names and names[0][0] != "??":
                for n, pos in names:         # innermost first
                    w("x %s (%s)%s\n" % (n, dso, " @ " + pos.split(" (discriminator")[0] if lines_out else ""))
            else:
                w("x %s (%s)\n" % (sym, dso))
        w("\n")


if __name__ == "__main__":
    main()
