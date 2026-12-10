#!/usr/bin/env python3
"""Compare the Pandora outputs of two layouts event by event, whatever the number of slices.

    compare_reco_parts.py <runs dir a> <runs dir b> <number of runs>

All branches that the tables stage reads from these files (digitised cells and their links, clusters, PFOs, event number)
must hold the same bytes, with the slices of a run joined in order. Run in the image of the tables stage.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import awkward as ak
import numpy as np
import uproot

sys.path.insert(0, str(Path(__file__).resolve().parent))
COLL = ("digi", "GaudiPandora", "_digi", "_GaudiPandora", "EventHeader")


def load(d):
    parts = []
    for p in sorted(Path(d, "reco_parts").glob("reco_part_*.root")):
        t = uproot.open(open(p, "rb", buffering=0)).file.root_directory["events"]
        parts.append((t, [b.name for top in t.branches if top.name.startswith(COLL)
                          for b in (top.branches or [top]) if b.interpretation is not None]))
    names = parts[0][1]
    return names, {n: ak.concatenate([t[n].array() for t, _ in parts]) for n in names}


def same(x, y):
    nx, ny = ak.num(x), ak.num(y)
    if len(x) != len(y) or not ak.all(nx == ny):
        return False
    return ak.to_buffers(ak.flatten(x))[2].keys() == ak.to_buffers(ak.flatten(y))[2].keys() and \
        np.asarray(ak.flatten(x)).tobytes() == np.asarray(ak.flatten(y)).tobytes()


def one(i):
    na, a = load(Path(sys.argv[1], str(i)))
    nb, b = load(Path(sys.argv[2], str(i)))
    bad = sorted(set(na) ^ set(nb)) + [n for n in na if n in b and not same(a[n], b[n])]
    return i, len(na), len(next(iter(a.values()))), bad


with ProcessPoolExecutor(32) as ex:
    r = list(ex.map(one, range(int(sys.argv[3]))))
bad = [(i, b[:4], len(b)) for i, _, _, b in r if b]
print("%d of %d runs identical, %d events, %d branches each%s" % (len(r) - len(bad), len(r), sum(x[2] for x in r), r[0][1],
                                                              "; different: %s" % bad[:4] if bad else ""))
sys.exit(bool(bad))
