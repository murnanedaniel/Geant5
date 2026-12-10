#!/usr/bin/env python3
"""HCal cells at pileup 200 from simulated single collisions (docs/benchmarks/em_settings.md).

  pileup_overlay.py extract <directory with */edm4hep.root, or one file> <out.npz>     needs uproot
  pileup_overlay.py compare --signal REF.npz[,..] ARM.npz[,..] --pileup REF.npz[,..] ARM.npz[,..] [--mu 200] [--json f]

extract keeps the cells of the two HCal collections of every event: cell number and energy, after the readout window of the simulation.
compare builds bunch crossings: one signal event and a Poisson number of pileup events, deposits of one cell summed over the collisions, then
the threshold of the digitisation (250 keV). Both arms get the same events in every crossing. No pileup event and no signal event is used twice in an
arm, so the crossings are independent, and the error of a shift comes from their paired differences.
Signal events that are left over are used too: the value with pileup is the mean over the crossings of (with pileup - signal alone) plus the mean of
signal alone over all signal events. This has the same expectation as the plain mean and takes the noise of the ttbar event out of it.
The sum uses the energy after the 25 ns window. The 10 ns window of the digitiser, its smearing and the electronics noise are not applied.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HCAL = ["HCalBarrel", "HCalEndcap"]
THRESHOLD = 250e-6  # GeV


def extract_part(part):
    import awkward as ak
    import uproot
    path, start, stop = part
    t = uproot.open(path)["events"]
    read = lambda branch: t[branch].array(entry_start=start, entry_stop=stop)
    number = ak.to_numpy(ak.flatten(read("EventHeader/EventHeader.eventNumber")))
    if len(np.unique(number)) != len(number):
        sys.exit("%s: an event number comes twice" % path)
    first = np.argsort(number)
    out = [number[first]]
    for name in HCAL:
        ids, es = (read("%sCollection/%sCollection.%s" % (name, name, v))[first] for v in ("cellID", "energy"))
        out += [ak.to_numpy(ak.num(es)), ak.to_numpy(ak.flatten(ids)).astype(np.uint64), ak.to_numpy(ak.flatten(es)).astype(np.float32)]
    return out


def extract(top, out):
    from concurrent.futures import ProcessPoolExecutor
    import glob
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from em_layers import chunks
    files = [top] if os.path.isfile(top) else sorted(glob.glob(os.path.join(top, "*", "edm4hep.root")))
    if not files:
        sys.exit("no files in " + top)
    with ProcessPoolExecutor(min(int(os.environ.get("G5_EXTRACT_PROCS", 64)), 64)) as ex:
        todo = [c for f in ex.map(chunks, files) for c in f]
        parts = list(ex.map(extract_part, todo))
    where = np.concatenate([np.full(len(p[0]), files.index(c[0])) for c, p in zip(todo, parts)])
    number = np.concatenate([p[0] for p in parts])
    order = np.lexsort((number, where))
    # The number in the name of the worker directory (w007), so that a missing worker cannot shift the others.
    # A single file outside a worker directory (a run of the gate) has the number 0: the name of the output tells the runs apart.
    parents = [os.path.basename(os.path.dirname(os.path.abspath(f))) for f in files]
    worker = np.array([int(p[1:]) if p[0] == "w" and p[1:].isdigit() else 0 for p in parents])
    if len(set(worker)) != len(files):
        sys.exit("two worker directories with the same number in " + top)
    d = {"worker": worker[where[order]].astype(np.int32), "number": number[order].astype(np.int64)}
    if len({(a, b) for a, b in zip(d["worker"], d["number"])}) != len(number):
        sys.exit("an event number comes twice")
    for c, name in enumerate(HCAL):
        counts, ids, es = (np.concatenate([p[1 + 3 * c + i] for p in parts]) for i in range(3))
        starts = np.concatenate([[0], np.cumsum(counts)])
        take = np.concatenate([np.arange(starts[i], starts[i + 1]) for i in order]) if len(ids) else np.zeros(0, int)
        d.update({"n_" + name: counts[order].astype(np.int32), "id_" + name: ids[take], "e_" + name: es[take]})
    np.savez(out, **d)


class Sample:
    """The events of several files, in the order given."""
    def __init__(self, spec):
        f = [np.load(p) for p in spec.split(",")]
        # The name of a file without its arm says which input it is: pileup_12_born2.npz -> pileup_12.
        self.source = [os.path.basename(p).rsplit("_", 1)[0] for p in spec.split(",")]
        if len(set(self.source)) != len(self.source):
            sys.exit("a file comes twice in " + spec[:200])
        self.key = np.concatenate([np.stack([np.full(len(x["number"]), i), x["worker"], x["number"]], 1) for i, x in enumerate(f)])
        self.cells = {}
        for c in HCAL:
            n = np.concatenate([x["n_" + c] for x in f]).astype(np.int64)
            self.cells[c] = (np.concatenate([[0], np.cumsum(n)]), np.concatenate([x["id_" + c] for x in f]), np.concatenate([x["e_" + c] for x in f]).astype(float))

    def slice(self, c, lo, hi):
        o, i, e = self.cells[c]
        return i[o[lo]:o[hi]], e[o[lo]:o[hi]]


def numbers(ids, e):
    """Cells and energy above threshold, cells and energy of those that stay below it, after summing the deposits of each cell."""
    _, inverse = np.unique(ids, return_inverse=True)
    s = np.bincount(inverse, weights=e)
    over = s > THRESHOLD
    return over.sum(), s[over].sum(), (~over).sum(), s[~over].sum()


QUANTITIES = ["cells above threshold", "energy above threshold", "cells below threshold", "energy of the cells below threshold"]


def compare(signal, pileup, mu, crossings=None, seed=1):
    s, p = ([Sample(x) for x in pair] for pair in (signal, pileup))
    for what, (a, b) in (("signal", s), ("pileup", p)):
        if a.source != b.source or a.key.shape != b.key.shape or not (a.key == b.key).all():
            sys.exit("the two arms do not have the same %s events" % what)
    rng = np.random.default_rng(seed)
    n = rng.poisson(mu, len(s[0].key))
    mix = rng.permutation(len(n))            # the signal events in an order that does not depend on their files, the same in both arms
    edge = np.concatenate([[0], np.cumsum(n)])
    use = int(np.searchsorted(edge, len(p[0].key), side="right")) - 1
    use = min(use, len(s[0].key), crossings or use)
    if crossings and use < crossings:
        sys.exit("only %d crossings, not %d" % (use, crossings))
    if use < 20 or 0 < len(mix) - use < 20:
        sys.exit("%d crossings and %d signal events left over: too few for an error" % (use, len(mix) - use))
    out = {"crossings": use, "mu": mu, "pileup_events": int(edge[use]), "signal_events": len(s[0].key), "shifts": {}, "spread_per_crossing": {}}
    print("%d crossings with %.1f pileup events on average, %d of %d pileup events used, %d signal events"
          % (use, edge[use] / max(use, 1), edge[use], len(p[0].key), len(s[0].key)))
    for c in HCAL:
        alone = np.array([[numbers(*s[arm].slice(c, k, k + 1)) for k in mix] for arm in (0, 1)], dtype=float)   # arm, signal event, quantity
        full = np.zeros((2, use, 4))                                                                                         # arm, crossing, quantity
        for arm in (0, 1):
            for k in range(use):
                i0, e0 = s[arm].slice(c, mix[k], mix[k] + 1)
                i1, e1 = p[arm].slice(c, edge[k], edge[k + 1])
                full[arm, k] = numbers(np.concatenate([i0, i1]), np.concatenate([e0, e1]))
        for level, label in enumerate(("signal alone", "with pileup")):
            for q, name in enumerate(QUANTITIES):
                a, b = alone[0, :, q], alone[1, :, q]
                if not a.mean() > 0 or not b.mean() > 0:
                    sys.exit("%s, %s: nothing to compare" % (c, name))
                if level == 0:
                    ma, mb = a.mean(), b.mean()
                    err = np.std(b / mb - a / ma, ddof=1) / math.sqrt(len(a))
                else:
                    da, db = full[0, :, q] - a[:use], full[1, :, q] - b[:use]
                    ma, mb = da.mean() + a.mean(), db.mean() + b.mean()
                    d, x = db / mb - da / ma, b / mb - a / ma
                    # Two independent groups: the signal events in a crossing, and those left over.
                    m = len(x)
                    err = math.sqrt(np.var(d + x[:use] * use / m, ddof=1) / use + (np.var(x[use:], ddof=1) * (m - use) / m ** 2 if m > use else 0.0))
                    out["spread_per_crossing"]["%s, %s" % (c, name)] = [100 * float(np.std(d, ddof=1)), 100 * float(np.std(x, ddof=1))]
                r = mb / ma
                err *= 100 * r
                a = np.array(ma)
                out["shifts"]["%s, %s, %s" % (c, label, name)] = [100 * (r - 1), err, float(ma)]
                print("  %-11s %-13s %-37s %+.3f +- %.3f %%   mean of the reference %.5g" % (c, label, name, 100 * (r - 1), err, a.mean()))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["extract", "compare"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--signal", nargs=2)
    ap.add_argument("--pileup", nargs=2)
    ap.add_argument("--mu", type=float, default=200)
    ap.add_argument("--crossings", type=int, help="exactly this many; an error if the events do not suffice")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.mode == "extract":
        return extract(*a.args)
    out = compare(a.signal, a.pileup, a.mu, a.crossings)
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
