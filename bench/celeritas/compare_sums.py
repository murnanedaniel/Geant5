#!/usr/bin/env python3
"""Per-event hit counts and energy sums of two pools of EDM4hep files, joined on the event number.

    compare_sums.py <pool dir A (reference)> <pool dir B> [--by-worker]

Each pool directory holds <worker>/edm4hep.root. Events are matched by EventHeader.eventNumber;
a duplicate or unmatched event stops the comparison. The error of a relative difference is a
bootstrap over the matched events of mean(B) / mean(A) - 1. --by-worker: the event number is counted within a
worker (second-pass runs on a bank), so events are matched by worker directory and number; the file name may be
out.edm4hep.root.
"""
import glob
import sys

import numpy as np
import uproot


def load(pool, by_worker=False):
    out = {}
    for path in sorted(glob.glob(pool + "/*/*edm4hep.root")):
        tree = uproot.open(path)["events"]
        keys = [k for k in tree.keys() if k.endswith(".energy") or k.endswith(".eDep")
                or k == "MCParticles/MCParticles.PDG"]
        arrs = tree.arrays(keys + ["EventHeader/EventHeader.eventNumber"], library="np")
        ids = [int(x[0]) for x in arrs["EventHeader/EventHeader.eventNumber"]]
        for i, ev in enumerate(ids):
            if by_worker:
                ev = (path.split("/")[-2], ev)
            if ev in out:
                raise SystemExit("duplicate event number %s in %s" % (ev, pool))
            row = out[ev] = {}
            for k in keys:
                c = k.split("/")[0]
                row[c + ":n"] = float(len(arrs[k][i]))
                if "PDG" not in k:
                    row[c + ":E"] = float(np.sum(arrs[k][i]))
    return out


def main():
    by = "--by-worker" in sys.argv
    a, b = load(sys.argv[1], by), load(sys.argv[2], by)
    if set(a) != set(b):
        raise SystemExit("event sets differ: %d only in A, %d only in B" % (len(set(a) - set(b)), len(set(b) - set(a))))
    ids = sorted(a)
    print("matched events", len(ids))
    rng = np.random.default_rng(1)
    boot = rng.integers(0, len(ids), size=(2000, len(ids)))
    for k in sorted(a[ids[0]]):
        if "Contributions" in k:
            continue
        x = np.array([a[i][k] for i in ids])
        y = np.array([b[i][k] for i in ids])
        if x.sum() == 0 and y.sum() == 0:
            continue
        if x.sum() == 0:
            print("%-34s A is zero, B mean %.4f" % (k, y.mean()))
            continue
        r = y.mean() / x.mean() - 1
        rs = y[boot].mean(axis=1) / x[boot].mean(axis=1) - 1
        print("%-34s A %12.4f B %12.4f diff %+7.2f%% +- %.2f" % (k, x.mean(), y.mean(), 100 * r, 100 * rs.std(ddof=1)))


if __name__ == "__main__":
    main()
