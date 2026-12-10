#!/usr/bin/env python3
"""Test of pileup_overlay.py on made-up cells: deposits below the threshold add up over the collisions, and a known loss is found."""
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pileup_overlay import HCAL, compare, numbers  # noqa: E402

over, eover, under, eunder = numbers(np.array([7, 7, 8, 9], np.uint64), np.array([200e-6, 100e-6, 200e-6, 900e-6]))
assert (over, under) == (2, 1) and abs(eover - 1200e-6) < 1e-12 and abs(eunder - 200e-6) < 1e-12


def write(path, events, cells, keep, seed, scale):
    rng = np.random.default_rng(seed)
    d = {"worker": np.zeros(events, np.int32), "number": np.arange(events)}
    for c in HCAL:
        e = rng.exponential(scale, (events, cells)).astype(np.float32)
        ids = rng.integers(0, 4000, (events, cells)).astype(np.uint64)
        m = (e > 100e-6) | (rng.random((events, cells)) < keep)
        d.update({"n_" + c: m.sum(1), "id_" + c: ids[m], "e_" + c: e[m]})
    np.savez(path, **d)


with tempfile.TemporaryDirectory() as t:
    f = lambda x: os.path.join(t, x + ".npz")
    for name, keep in (("ref", 1.0), ("same", 1.0), ("loss", 0.5)):     # loss: half of the deposits below 100 keV are missing
        write(f("s_" + name), 100, 300, keep, 1, 400e-6)
        write(f("p_" + name), 1200, 40, keep, 2, 200e-6)
    same = compare((f("s_ref"), f("s_same")), (f("p_ref"), f("p_same")), 20)
    assert all(v[0] == 0 and v[1] == 0 for v in same["shifts"].values()) and 50 < same["crossings"] <= 65
    loss = compare((f("s_ref"), f("s_loss")), (f("p_ref"), f("p_loss")), 20)["shifts"]
    # The same by hand: one dictionary per crossing.
    rng = np.random.default_rng(1)
    n, mix = rng.poisson(20, 100), rng.permutation(100)
    use = same["crossings"]
    for c in HCAL:
        total = []
        for x in ("ref", "loss"):
            sig, pu = np.load(f("s_" + x)), np.load(f("p_" + x))
            at = [np.concatenate([[0], np.cumsum(d["n_" + c])]) for d in (sig, pu)]
            count, k0, alone = 0, 0, []
            for k in mix:
                cell = {}
                for i, e in zip(sig["id_" + c][at[0][k]:at[0][k + 1]].tolist(), sig["e_" + c][at[0][k]:at[0][k + 1]].tolist()):
                    cell[i] = cell.get(i, 0.0) + e
                alone.append(sum(v > 250e-6 for v in cell.values()))
            for k in range(use):
                cell = {}
                for d, o, lo, hi in ((sig, at[0], mix[k], mix[k] + 1), (pu, at[1], k0, k0 + n[k])):
                    for i, e in zip(d["id_" + c][o[lo]:o[hi]].tolist(), d["e_" + c][o[lo]:o[hi]].tolist()):
                        cell[i] = cell.get(i, 0.0) + e
                k0 += n[k]
                count += sum(v > 250e-6 for v in cell.values())
            total.append((count - sum(alone[:use])) / use + sum(alone) / 100)
        m, e, _ = loss[c + ", with pileup, cells above threshold"]
        assert abs(m - 100 * (total[1] / total[0] - 1)) < 1e-9, (m, total)
        # The loss lies below the threshold in one collision, and reaches the cells above it with pileup.
        assert m + 5 * e < loss[c + ", signal alone, cells above threshold"][0]
print("ok")
