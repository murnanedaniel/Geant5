#!/usr/bin/env python3
"""One sorted bank file from the files of a first pass (G5EmBankStackAction, G5EmBankStepAction).

    sort_bank.py <pool dir> <out file> [number of workers]

<pool dir> holds one directory per worker with bank_*.bin. Events are numbered worker by worker, in the order
of their number in the worker. Output: int64 N, int64 offsets[N + 1], then the records sorted by event.
"""
import glob
import sys

import numpy as np

RECORD = np.dtype([("event", "i4"), ("track", "i4"), ("parent", "i4"), ("pdg", "i4"), ("ptype", "i2"), ("psub", "i2"),
                   ("flag", "i4"), ("x", "f8", 3), ("t", "f8"), ("e", "f8"), ("d", "f4", 3), ("w", "f4")])


def main():
    parts, counts = [], []
    workers = sorted({f.rsplit("/", 1)[0] for f in glob.glob(sys.argv[1] + "/*/bank_*.bin")})
    for w in workers[:int(sys.argv[3]) if len(sys.argv) > 3 else None]:
        b = np.concatenate([np.fromfile(f, RECORD) for f in sorted(glob.glob(w + "/bank_*.bin"))])
        b = b[b["e"] > 0]
        ids, n = np.unique(b["event"], return_counts=True)
        parts.append(b[np.argsort(b["event"], kind="stable")])
        counts.extend(n)
    off = np.concatenate([[0], np.cumsum(counts)]).astype("i8")
    with open(sys.argv[2], "wb") as f:
        np.array([len(counts)], "i8").tofile(f)
        off.tofile(f)
        for b in parts:
            b.tofile(f)
    print("events %d particles %d mean %.0f" % (len(counts), off[-1], off[-1] / len(counts)))


if __name__ == "__main__":
    main()
