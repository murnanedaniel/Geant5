"""Bind placement indices to the table export by material, composition and cuts.

Geant4 assigns local indices during detector construction. A separate address
space may enumerate the same cuts in a different order. Check the entire
record, including the step-to-placement join, before publishing a mapping.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from record_summary import STEP

INPUT = np.dtype({"names": ["event", "track", "step", "pdg", "volume"],
                  "formats": ["i4"] * 5, "offsets": [0, 4, 8, 12, 16], "itemsize": 248})
PLACE = np.dtype({"names": ["couple"], "formats": ["i4"], "offsets": [132], "itemsize": 280})
ELEMENTS = {"Air": [7, 8, 18], "Silicon": [14], "siPCBMix": [1, 6, 8, 14, 17, 29],
            "G10": [1, 6, 8, 14, 17], "GroundOrHVMix": [1, 6, 7, 8, 29],
            "Polystyrene": [1, 6], "TungstenDens24": [26, 28, 74], "Steel235": [6, 26]}


def table_indices(directory):
    log = (directory / "observed/w000/log.txt").read_text()
    state = json.loads((directory / "hep.json").read_text())
    data = state["fData"]
    data_parameters = state["fParameters"]
    materials = data["fTheMaterialData"]["fMaterialData"]
    cuts = data["fTheMatCutData"]
    result = {}
    for region, name, ranges, energies in re.findall(
            r"G5_EM_COUPLE region=(\S+) material=(\S+) range_mm=(\S+) energy_keV=(\S+)", log):
        if not region.startswith(("ECal", "HCal", "G5Absorber")):
            continue
        assert ranges == "0.7,0.7,0.7", (name, ranges)
        expected = list(map(float, energies.split(",")))
        # G4HepEm clamps the electron threshold to the tracking floor.
        expected[1] = max(expected[1], 1000 * data_parameters["fElectronTrackingCut"])
        matches = []
        for index, row in enumerate(cuts["fMatCutData"]):
            if sorted(materials[row["fHepEmMatIndex"]]["fElementVect"]) != ELEMENTS[name]:
                continue
            values = [1000 * row[f"fSec{k}ProdCutE"] for k in ("Gam", "El", "Pos")]
            # The Geant4 diagnostic prints four significant digits.
            if np.allclose(values, expected, rtol=0.00051, atol=0):
                target = row["fG4MatCutIndex"]
                assert cuts["fG4MCIndexToHepEmMCIndex"][target] == index
                matches.append(target)
        assert len(matches) == 1, (name, matches)
        result[name], = matches
    assert set(result) == set(ELEMENTS)
    return result


def first_key(row):
    return tuple(int(row[k]) for k in ("event", "track", "step"))


def check(job, path):
    record = path.parent
    suffix = path.stem[6:]
    volumes = {}
    for line in (record / f"names_{suffix}.txt").read_text().splitlines():
        _, number, _, name, _ = line.split()
        volumes[int(number)] = name
    # Map names to compact codes. Unused track-end volumes may lie outside ODD calo.
    names = list(ELEMENTS)
    codes = np.array([names.index(volumes[i]) if volumes[i] in names else -1 for i in range(len(volumes))])
    steps = np.memmap(path, dtype=STEP, mode="r")
    counts = Counter()
    offset = 0
    for lo in range(0, len(steps), 250000):
        part = steps[lo:lo + 250000]
        charged = part[np.abs(part["pdg"]) == 11]
        if not len(charged):
            continue
        if not offset:
            tid = files[job][first_key(charged[0])]
            states = np.memmap(record / f"{tid}.input", dtype=INPUT, mode="r")
            places = np.memmap(record / f"{tid}.places", dtype=PLACE, mode="r")
        batch = states[offset:offset + len(charged)]
        offset += len(batch)
        for key in ("event", "track", "step", "pdg"):
            assert np.array_equal(batch[key], charged[key]), (path, key, offset)
        assert np.all(batch["volume"] >= 0)
        local = places["couple"][batch["volume"]]
        assert np.array_equal(local, charged["couple"]), (path, "couple", offset)
        material = codes[charged["volume"]]
        assert np.all(material >= 0)
        bins = np.bincount(local * len(names) + material)
        for k in np.nonzero(bins)[0]:
            counts[int(k // len(names)), names[k % len(names)]] += int(bins[k])
    assert offset == len(states)
    return tid, counts


def publish(job, checks):
    directory = root / f"cpu-{job}"
    output = destination / job
    target = output / "record"
    target.mkdir(parents=True)
    counts = Counter()
    assert sorted(tid for tid, _ in checks) == list(range(16))
    for _, tally in checks:
        counts.update(tally)
    mapping = {}
    changed = 0
    for (local, name), count in sorted(counts.items()):
        index = tables[job][name]
        assert mapping.setdefault(local, index) == index
        if index != local:
            changed += count
        print(job, name, local, index, count, flush=True)
    assert set(mapping.values()) == set(tables[job].values())
    for src in (directory / "record").iterdir():
        if src.suffix != ".places":
            (target / src.name).symlink_to(src)
            continue
        places = np.fromfile(src, dtype=PLACE)
        before = places["couple"].copy()
        for local, index in mapping.items():
            places["couple"][before == local] = index
        places.tofile(target / src.name)
    for name in ("identity.json", "observed", "pinned", "hep.json", "wentzel.bin"):
        (output / name).symlink_to(directory / name)
    total = sum(counts.values())
    manifest = dict(record=job, inputs=total, changed=changed, mapping=mapping)
    (output / "alignment.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
    print(job, "charged", total, "remapped", changed, flush=True)


root = Path(sys.argv[1]).resolve()
destination = Path(sys.argv[2]).resolve()
files, tables = {}, {}
jobs = sys.argv[3:]
for job in jobs:
    directory = root / f"cpu-{job}"
    tables[job] = table_indices(directory)
    files[job] = {first_key(np.fromfile(path, dtype=INPUT, count=1)[0]): int(path.stem)
                  for path in (directory / "record").glob("*.input")}
    assert len(files[job]) == 16
with ThreadPoolExecutor(32) as pool:
    tasks = {job: [pool.submit(check, job, path)
                   for path in (root / f"cpu-{job}/record").glob("steps_*.bin")] for job in jobs}
    for job in jobs:
        publish(job, [task.result() for task in tasks[job]])
