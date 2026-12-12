"""Post-run diagnostic for steps at a surface. Read raw paths, exclude at-rest calls."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np

source, output = map(Path, sys.argv[1:])
inputs = np.dtype({"names": ["event", "track", "step", "boundary", "rest", "distance"],
                   "formats": ["i4", "i4", "i4", "i4", "i4", "f8"],
                   "offsets": [0, 4, 8, 24, 28, 112], "itemsize": 248})
reference = np.dtype("3i4,i4,f8,f8")
replay = np.dtype({"names": ["key", "geo"], "formats": ["3i4", "f8"],
                   "offsets": [0, 88], "itemsize": 120})


def compare(file):
    s = np.memmap(file, dtype=inputs, mode="r")
    cpu = np.memmap(file.with_suffix(".ref"), dtype=reference, mode="r")
    gpu = np.memmap(output / (file.stem + ".gpu"), dtype=replay, mode="r")
    assert len(s) == len(cpu) == len(gpu)
    counts = np.zeros(8, dtype=np.int64)
    for start in range(0, len(s), 250000):
        part = slice(start, start + 250000)
        a, b, state = cpu[part], gpu[part], s[part]
        assert np.array_equal(a["f0"], b["key"])
        for i, label in enumerate(("event", "track", "step")):
            assert np.array_equal(a["f0"][:, i], state[label])
        mobile = state["rest"] == 0
        edge = mobile & (state["boundary"] == 1)
        zero = edge & (a["f2"] < 1e-9)
        nonzero = zero & (state["distance"] > 1e-9)
        counts += [len(a), mobile.sum(), edge.sum(), zero.sum(), nonzero.sum(),
                   (nonzero & (b["geo"] > 1e-9)).sum(), (zero & (b["geo"] > 0.001)).sum(),
                   (edge & (b["geo"] < 1e-9)).sum()]
    return counts


with ThreadPoolExecutor(16) as pool:
    totals = np.sum(list(pool.map(compare, sorted(source.glob("*.input")))), axis=0)
for name, n in zip(("rows", "moving", "boundary", "cpu_zero", "cpu_zero_query_positive",
                    "cpu_zero_query_and_gpu_positive", "cpu_zero_gpu_over_um", "gpu_zero"), totals):
    print(name, n)
