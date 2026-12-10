#!/usr/bin/env python3
"""Compare the step records of two runs with --electron-trace, one thread each, field by field and bit by bit.

  python3 bench/telemetry/compare_steps.py <dir of run 1> <dir of run 2> [--json out.json]

Exits with 0 only if both runs have the same steps in the same order and no field of any step differs.
"""
import argparse
import json
import os
import sys

import numpy as np

REC = np.dtype([("track", "<u8"), ("length", "<u8"), ("safety", "<u8"), ("step", "<u4"), ("volume", "<i4"), ("hash", "<u8")])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--json")
    o = ap.parse_args()
    names = sorted(os.listdir(o.a))
    res, ok = {}, bool(names) and names == sorted(os.listdir(o.b))
    if not ok:
        print("the runs have different files:", names, sorted(os.listdir(o.b)))
    for f in names if ok else []:
        x, y = (np.fromfile(os.path.join(d, f), REC) for d in (o.a, o.b))
        n = min(len(x), len(y))
        r = {"steps": [len(x), len(y)], "differ": {k: int((x[k][:n] != y[k][:n]).sum()) for k in REC.names}}
        bad = np.nonzero(x[:n] != y[:n])[0]
        if len(bad):
            i = bad[0]
            r["first"] = {"index": int(i), "a": str(x[i]), "b": str(y[i])}
        ok = ok and n > 0 and len(x) == len(y) and not len(bad)
        res[f] = r
        print(f, json.dumps(r))
    print("ALL STEPS EQUAL" if ok else "STEPS DIFFER")
    if o.json:
        json.dump({"equal": ok, "files": res}, open(o.json, "w"), indent=1)
    return 0 if ok else 1


sys.exit(main())
