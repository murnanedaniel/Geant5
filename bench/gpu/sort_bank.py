#!/usr/bin/env python3
"""One sorted bank file from the files of a first pass (G5EmBankStackAction, G5EmBankStepAction).

    sort_bank.py <pool dir> <out file> <events per worker> [number of workers]

<pool dir> holds one directory per worker (w*), each with bank_*.bin. Bank event i is event i modulo <events per
worker> of worker i // <events per worker>; an event without particles keeps its place. Output: int64 N, int64
offsets[N + 1], then the records sorted by event. <out file>.json lists the workers and counts the records left out
because their kinetic energy is zero, by particle.
"""
import glob
import json
import sys

import numpy as np

RECORD = np.dtype([("event", "i4"), ("track", "i4"), ("parent", "i4"), ("pdg", "i4"), ("ptype", "i2"), ("psub", "i2"),
                   ("flag", "i4"), ("x", "f8", 3), ("t", "f8"), ("e", "f8"), ("d", "f4", 3), ("w", "f4")])


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    per = int(sys.argv[3])
    workers = sorted(glob.glob(sys.argv[1] + "/w*/"))[:int(sys.argv[4]) if len(sys.argv) > 4 else None]
    if not workers:
        raise SystemExit("no worker directories in " + sys.argv[1])
    parts, counts, zero, empty = [], [], {}, 0
    for w in workers:
        files = sorted(glob.glob(w + "bank_*.bin"))
        b = np.concatenate([np.fromfile(f, RECORD) for f in files]) if files else np.zeros(0, RECORD)
        if len(b) and (b["event"].min() < 0 or b["event"].max() >= per):
            raise SystemExit("%s has event numbers outside 0 to %d" % (w, per - 1))
        for pdg in np.unique(b["pdg"][b["e"] <= 0]):
            zero[int(pdg)] = zero.get(int(pdg), 0) + int(((b["pdg"] == pdg) & (b["e"] <= 0)).sum())
        b = b[b["e"] > 0]
        n = np.bincount(b["event"], minlength=per)
        empty += int((n == 0).sum())
        counts.extend(n)
        parts.append(b[np.argsort(b["event"], kind="stable")])
    off = np.concatenate([[0], np.cumsum(counts)]).astype("i8")
    with open(sys.argv[2], "wb") as f:
        np.array([len(counts)], "i8").tofile(f)
        off.tofile(f)
        for b in parts:
            b.tofile(f)
    info = {"events": len(counts), "events_per_worker": per, "workers": workers, "particles": int(off[-1]),
            "empty_events": empty, "left_out_zero_energy_by_pdg": zero}
    with open(sys.argv[2] + ".json", "w") as f:
        json.dump(info, f, indent=1)
    print({k: v for k, v in info.items() if k != "workers"})


if __name__ == "__main__":
    main()
