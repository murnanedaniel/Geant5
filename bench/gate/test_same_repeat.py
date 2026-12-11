#!/usr/bin/env python3
"""Cases for the layer part of same_repeat.py, with made-up cells."""
import sys
import os

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from same_repeat import CALO, check_layers, hcal_layers

EVENTS, LAYERS = 200, 50


def sample():
    rng = np.random.default_rng(3)
    cells, parts = {"number": np.arange(EVENTS)}, {}
    for c in CALO:
        n = rng.integers(20, 400, EVENTS)
        cells["n_" + c], cells["id_" + c] = n, rng.integers(1, 40, n.sum()).astype(np.uint64) << np.uint64(16)
        cells["e_" + c] = rng.exponential(1e-3, n.sum()).astype(np.float32)
        parts[c] = hcal_layers(cells, c, EVENTS, LAYERS)
    layers = {k: np.stack([parts[c][k] for c in CALO], axis=1) for k in ("cells", "above", "energy", "above_e")}
    layers["key"] = np.array(["file/%d" % i for i in range(EVENTS)])
    summary = {c: layers["above"][:, i].sum(1) for i, c in enumerate(CALO)}
    return layers, cells, {"all": sum(summary.values()), **summary}


def swapped(layers, calo, keys=("cells", "above", "energy", "above_e")):
    out = {k: v.copy() for k, v in layers.items()}
    for k in keys:
        out[k][:, calo, [3, 4]] = out[k][:, calo, [4, 3]]
    return out


def main():
    layers, cells, summary = sample()
    key = layers["key"]
    calos = {k: v[:, [1, 0, 2, 3]] if v.ndim == 3 else v for k, v in layers.items()}
    events = {k: np.roll(v, 1, axis=0) if v.ndim == 3 else v for k, v in layers.items()}
    cases = [("as written", layers, key, True), ("two layers swapped in the HCal barrel", swapped(layers, 2), key, False), ("in the HCal endcap", swapped(layers, 3), key, False),
             ("only the energy swapped", swapped(layers, 3, ("energy",)), key, False), ("two calorimeters swapped", calos, key, False), ("events shifted", events, key, False),
             ("other event keys", layers, key[::-1], False), ("two layers swapped in the ECal: not seen, as the output says", swapped(layers, 0), key, True)]
    wrong = [name for name, x, k, good in cases if (not check_layers(x, cells, k, summary, EVENTS)[0]) != good]
    print("%d cases, wrong: %s" % (len(cases), ", ".join(wrong) or "none"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
