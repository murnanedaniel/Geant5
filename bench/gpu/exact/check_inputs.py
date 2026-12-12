"""Read only the input record and check that each reference row has the same key."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

expected = int(sys.argv[2]) if len(sys.argv) > 2 else 16

import numpy as np

directory = Path(sys.argv[1]) / "record"

def check(path):
    states = np.memmap(path, dtype=[("key", "i4", 3), ("pdg", "i4"), ("volume", "i4"),
        ("neighbor", "i4"), ("boundary", "i4"), ("rest", "i4"), ("pos", "f8", 3),
        ("dir", "f8", 3), ("time", "f8"), ("energy", "f8"), ("safety", "f8"),
        ("previous", "f8"), ("distance", "f8"), ("isotropic", "f8"), ("bz", "f8"),
        ("left", "f8", 5), ("mfp", "f8", 5), ("urban", "f8", 3), ("first", "i4"), ("status", "i4")], mode="r")
    refs = np.memmap(path.with_suffix(".ref"), dtype=[("key", "i4", 3), ("status", "i4"),
        ("geo", "f8"), ("path", "f8")], mode="r")
    assert np.array_equal(states["key"], refs["key"])
    assert np.all(np.abs(states["pdg"]) == 11)
    assert np.all(states["bz"] == 0)
    assert np.all((states["energy"] == 0) == (states["rest"] == 1))
    assert np.all(np.isfinite(refs["path"]) & (refs["path"] >= 0))
    assert np.all(np.isfinite(refs["geo"]) & (refs["geo"] >= 0))
    assert np.any(states["left"][:, 0] > 0) and np.any(states["first"] == 0)
    return (path.stem, np.unique(states["key"][:,0]).tolist(), len(states),
            int(states["rest"].sum()), int((states["energy"] >= 100).sum()),
            int((refs["path"] != refs["geo"]).sum()))

with ThreadPoolExecutor(16) as pool:
    rows = list(pool.map(check, sorted(directory.glob("*.input"))))
print("thread events charged at_rest high_energy different_paths")
for row in rows:
    print(*row)
assert sorted(e for row in rows for e in row[1]) == list(range(expected))
print("total", *[sum(r[i] for r in rows) for i in range(2,6)])
