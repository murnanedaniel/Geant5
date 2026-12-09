#!/usr/bin/env python3
"""Do two runs hold the same tracker hits when the order of the hits is ignored?

  python3 bench/gate/unordered.py <reference pool dir> <candidate pool dir> [--json out.json]

Each directory holds the worker directories of one pool (w000/edm4hep.root, ...), as written
by `bench.py throughput --keep-output`. Workers of the same name ran the same events with the
same seed. For every event and every tracker-hit collection the hits are compared three ways:

- ordered: field by field in the stored order (what bench/gate/bitwise.py tests);
- sorted: after sorting the hits of the collection by all their fields, cell id first. A hit
  is the row of all stored fields of the collection plus its link to the particle;
- rotated: whether the candidate order is the reference order with one leading block moved
  to the end (two blocks of hits swapped).

A collection that differs ordered and agrees sorted holds the same hits in another order.
This tool does not look at the other collections; bitwise.py says whether they agree.

Both pools must hold the same workers, every pair of files the same events and every
collection the same fields; anything else is an error (exit code 2). Hits are sorted
by the bit patterns of their fields, so that signed zeros and NaN have a fixed place.

Exit code: 0 if every collection agrees after sorting, 1 if not, 2 if the pools do not match.
"""
import argparse
import glob
import json
import os
import sys


def tracker_collections(tree):
    names = []
    for k in tree.keys(recursive=False):
        if "_%s_particle" % k in tree and "%s/%s.cellID" % (k, k) in tree and "%s/%s.pathLength" % (k, k) in tree:
            names.append(k)
    return sorted(names)


def columns(tree, coll):
    import awkward as ak
    cols = {}
    for b in list(tree[coll].branches) + list(tree["_%s_particle" % coll].branches):
        cols[b.name.split("/")[-1]] = b.array()
    return cols


def event_rows(cols, i):
    import awkward as ak
    import numpy as np
    out = []
    for name in sorted(cols, key=lambda n: (not n.endswith(".cellID"), n)):
        out.append((name, np.asarray(ak.to_numpy(cols[name][i]))))
    return out


def same(ra, rb, perm_a=None, perm_b=None):
    if [n for n, _ in ra] != [n for n, _ in rb] or any(x.dtype != y.dtype for (_, x), (_, y) in zip(ra, rb)):
        raise SystemExit("unordered.py: the two files do not store the same fields")
    for (_, x), (_, y) in zip(ra, rb):
        if len(x) != len(y):
            return False
        if perm_a is not None:
            x, y = x[perm_a], y[perm_b]
        if x.tobytes() != y.tobytes():
            return False
    return True


def order(rows):
    import numpy as np
    # lexsort sorts by the last key first: cell id is the primary key
    def bits(c):
        return c.view("u%d" % c.dtype.itemsize) if c.dtype.kind == "f" else c
    return np.lexsort([bits(c) for _, c in reversed(rows)])


def rotated(ra, rb):
    import numpy as np
    x, y = ra[0][1], rb[0][1]
    n = len(x)
    if n != len(y) or n == 0:
        return None
    for k in np.nonzero(x == y[0])[0]:
        idx = np.r_[k:n, 0:k]
        if all(a[idx].tobytes() == b.tobytes() for (_, a), (_, b) in zip(ra, rb)):
            return int(k)
    return None


def main(argv=None):
    import uproot
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    workers = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(a.reference, "*", "edm4hep.root")))
    others = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(a.candidate, "*", "edm4hep.root")))
    if not workers or workers != others:
        print("unordered.py: the pools do not hold the same workers", file=sys.stderr)
        return 2
    rep = {"reference": a.reference, "candidate": a.candidate, "workers": 0, "events_compared": 0, "duplicate_entries": 0, "collections": {}}
    for w in workers:
        pc = os.path.join(a.candidate, w, "edm4hep.root")
        with uproot.open(os.path.join(a.reference, w, "edm4hep.root")) as fa, uproot.open(pc) as fb:
            ta, tb = fa["events"], fb["events"]
            ea = ta["EventHeader/EventHeader.eventNumber"].array(library="np")
            eb = tb["EventHeader/EventHeader.eventNumber"].array(library="np")
            # An event stored more than once: the first copy is used, as in bitwise.py.
            ia, ib = {}, {}
            for i, x in enumerate(ea):
                ia.setdefault(int(x[0]), i)
            for i, x in enumerate(eb):
                ib.setdefault(int(x[0]), i)
            rep["duplicate_entries"] += len(ea) - len(ia) + len(eb) - len(ib)
            if set(ia) != set(ib) or not ia:
                print("unordered.py: %s does not hold the same events in both pools" % w, file=sys.stderr)
                return 2
            if tracker_collections(ta) != tracker_collections(tb):
                print("unordered.py: %s does not hold the same collections in both pools" % w, file=sys.stderr)
                return 2
            common = sorted(ia)
            rep["workers"] += 1
            rep["events_compared"] += len(common)
            for coll in tracker_collections(ta):
                ca, cb = columns(ta, coll), columns(tb, coll)
                c = rep["collections"].setdefault(coll, {"events": 0, "hits": 0, "differ_ordered": 0, "differ_sorted": 0,
                                                         "differ_ordered_and_rotated": 0})
                for ev in common:
                    ra, rb = event_rows(ca, ia[ev]), event_rows(cb, ib[ev])
                    c["events"] += 1
                    c["hits"] += len(ra[0][1])
                    if same(ra, rb):
                        continue
                    c["differ_ordered"] += 1
                    if len(ra[0][1]) != len(rb[0][1]) or not same(ra, rb, order(ra), order(rb)):
                        c["differ_sorted"] += 1
                    elif rotated(ra, rb) is not None:
                        c["differ_ordered_and_rotated"] += 1
    rep["same_hits_everywhere"] = all(c["differ_sorted"] == 0 for c in rep["collections"].values())
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=1)
    print("workers %d, events %d, duplicate entries %d" % (rep["workers"], rep["events_compared"], rep["duplicate_entries"]))
    print("collection events hits differ_ordered differ_sorted differ_ordered_and_rotated")
    for k, c in sorted(rep["collections"].items()):
        print(k, c["events"], c["hits"], c["differ_ordered"], c["differ_sorted"], c["differ_ordered_and_rotated"])
    print("SAME HITS" if rep["same_hits_everywhere"] else "DIFFERENT HITS")
    return 0 if rep["same_hits_everywhere"] else 1


if __name__ == "__main__":
    sys.exit(main())
