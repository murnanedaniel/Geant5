#!/usr/bin/env python3
"""Copy events [a, b) of a podio file, and all other categories whole. Run inside the simulation image.
   cut_events.py <in.root> <out.root> <a> <b>"""
import sys

from podio import root_io

src, dst, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
r, w = root_io.Reader(src), root_io.Writer(dst)
for c in r.categories:
    f = r.get(c)
    if c == "events":
        if len(f) < b:
            sys.exit("%s holds %d events, fewer than %d" % (src, len(f), b))
        for i in range(a, b):
            w.write_frame(f[i], c)
    else:
        for x in f:
            w.write_frame(x, c)
