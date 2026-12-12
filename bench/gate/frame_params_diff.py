#!/usr/bin/env python3
"""Frame parameters of two podio files, category by category, and which of them differ.

    frame_params_diff.py <a.root> <b.root>

For every category: the number of frames, the parameter keys of each side, and for keys on both sides with different values
the first differing frame with both values (cut to 300 characters). Events are matched by event number.
"""
import sys

from podio.root_io import Reader


def params(fr):
    return {k: str(fr.get_parameter(k)) for k in fr.parameters}


def main():
    ra, rb = Reader(sys.argv[1]), Reader(sys.argv[2])
    for c in sorted(set(ra.categories) | set(rb.categories)):
        fa = list(ra.get(c)) if c in ra.categories else []
        fb = list(rb.get(c)) if c in rb.categories else []
        print("== %s: %d frames against %d" % (c, len(fa), len(fb)))
        if c == "events":
            ka = {int(f.get("EventHeader")[0].getEventNumber()): f for f in fa}
            kb = {int(f.get("EventHeader")[0].getEventNumber()): f for f in fb}
            pairs = [(ka[n], kb[n]) for n in sorted(set(ka) & set(kb))]
        else:
            pairs = list(zip(fa, fb))
        shown = set()
        for i, (x, y) in enumerate(pairs):
            px, py = params(x), params(y)
            for k in sorted(set(px) | set(py)):
                if px.get(k) != py.get(k) and k not in shown:
                    shown.add(k)
                    print("  %s, frame %d: %r | %r" % (k, i, (px.get(k) or "<none>")[:300], (py.get(k) or "<none>")[:300]))
        if not shown:
            print("  all parameters equal in %d frame pairs" % len(pairs))


if __name__ == "__main__":
    main()
