#!/usr/bin/env python3
"""Tests of table_diff.py on small tables: python3 bench/window/test_table_diff.py"""
import copy
import json
import os
import struct
import subprocess
import sys
import tempfile

import pyarrow as pa
import pyarrow.parquet as pq

NAN1, NAN2 = [list(struct.unpack("2d", struct.pack("2Q", 0x7FF8000000000000 + k, 0x3FF0000000000000))) for k in (0, 1)]
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "table_diff.py")


def sample(extra):
    """Two events; with extra, event 1 has one more particle (id 1), so the ids after it move by one."""
    def part(ids, parents, daughters, t):
        n = len(ids)
        return {"particle_id": ids, "pdg_id": [11] * n, "time": t, **{c: [float(x) for x in t] for c in ("vx", "vy", "vz", "px", "py", "pz")},
                "parent_ids": parents, "daughter_ids": daughters}
    e0 = part([0, 1], [[], [0]], [[1], []], [0.0, 1.0])
    e1 = part([0, 1, 2], [[], [0], [0]], [[1, 2], [], []], [0.0, 5.0, 2.0]) if extra else part([0, 1], [[], [0]], [[1], []], [0.0, 2.0])
    k = 2 if extra else 1
    return {"truth/particles": [dict(event_id=0, **e0), dict(event_id=1, **e1)],
            "reco/tracks": [dict(event_id=0, d0=[0.5, float("nan")], majority_particle_id=[1, 2**64 - 1]),
                            dict(event_id=1, d0=[0.25, 1.0], majority_particle_id=[k, 0])]}


def run(a, b):
    with tempfile.TemporaryDirectory() as d:
        for arm, s in (("a", a), ("b", b)):
            for name, rows in s.items():
                os.makedirs(os.path.join(d, arm, name))
                cols = {c: [r[c] for r in rows] for c in rows[0]}
                t = pa.table({c: pa.array(v, pa.list_(pa.uint64())) if c == "majority_particle_id" else v for c, v in cols.items()})
                pq.write_table(t, os.path.join(d, arm, name, "t.parquet"))
        p = subprocess.run([sys.executable, TOOL, d + "/a", d + "/b", "--events", "2", "--json", d + "/o.json"], capture_output=True, text=True)
        out = json.load(open(d + "/o.json")) if os.path.exists(d + "/o.json") else None
        return p.returncode, out, p.stdout + p.stderr


def main():
    rc, o, log = run(sample(False), sample(False))
    assert rc == 0 and all(set(c) == {"same"} for c in o["columns"].values()), log
    # One particle more in the reference: ids move, nothing else.
    rc, o, log = run(sample(True), sample(False))
    assert rc == 0 and o["particles"] == {"ref": 1, "cand": 0, "events": 1, "end_differs": 0, "twins": 0, "ambiguous": 0, "twins_missing": 0, "merged_cells": 0}, log
    assert o["columns"]["tracks/majority_particle_id"] == {"same": 1, "renumbered": 1}, log
    assert o["columns"]["tracks/d0"] == {"same": 2}, log
    assert o["columns"]["particles/daughter_ids"] == {"same": 1, "moved": 1}, log
    # A particle that only the candidate has is never right.
    rc, o, log = run(sample(False), sample(True))
    assert rc == 1 and o["particles"]["cand"] == 1, log
    # A changed value, a hit given to another particle, a hit less, a lost relative.
    for table, col, val in (("reco/tracks", "d0", [0.25, 1.0000001]), ("reco/tracks", "majority_particle_id", [0, 0]),
                            ("reco/tracks", "d0", [0.25]), ("truth/particles", "daughter_ids", [[], []])):
        b = copy.deepcopy(sample(False))
        b[table][1][col] = val
        rc, o, log = run(sample(True), b)
        assert rc == 1 and [(x["table"], x["column"], x["event"]) for x in o["listed"] if x["class"] == "DIFFERENT"] == [(table.split("/")[1], col, 1)], log
    # A track of the particle that only one arm has. Particle 1 is a daughter of 0: the link may move to 0, to nothing else,
    # and only from the reference to the candidate. An equal number is not an equal particle.
    c = sample(True)
    c["reco/tracks"][1]["majority_particle_id"] = [1, 0]
    b = sample(False)
    b["reco/tracks"][1]["majority_particle_id"] = [0, 0]
    rc, o, log = run(c, b)
    assert rc == 0 and o["columns"]["tracks/majority_particle_id"] == {"same": 1, "moved": 1}, log
    assert run(sample(False), c)[0] == 1
    assert run(c, sample(False))[0] == 1
    # Deposits in a cell: those of particle 1 join those of particle 0, with the same sum.
    def cells(s, ids, energies):
        s["reco/calo_cells"] = [dict(event_id=0, contrib_particle_ids=[[0]], contrib_energies=[[1.0]]), dict(event_id=1, contrib_particle_ids=ids, contrib_energies=energies)]
        return s
    ref = cells(sample(True), [[0, 1], [2]], [[1.0, 2.0], [4.0]])
    rc, o, log = run(ref, cells(sample(False), [[0], [1]], [[3.0], [4.0]]))
    assert rc == 0 and o["columns"]["calo_cells/contrib_energies"] == {"same": 1, "moved": 1}, log
    assert run(ref, cells(sample(False), [[0], [1]], [[3.1], [4.0]]))[0] == 1
    assert run(ref, cells(sample(False), [[1], [1]], [[3.0], [4.0]]))[0] == 1
    assert o["particles"]["merged_cells"] == 1
    # Only a sum of deposits may be off by a rounding: not the energy of a particle that nothing joined, and not one that only moved.
    near = 4.0 * (1 + 5e-7)
    assert run(ref, cells(sample(False), [[0], [1]], [[3.0], [near]]))[0] == 1
    assert run(cells(sample(True), [[1], [2]], [[4.0], [4.0]]), cells(sample(False), [[0], [1]], [[near], [4.0]]))[0] == 1
    # An entry more than energies, and a particle named twice in a cell.
    for ids, energies in (([[0], [1, 0]], [[3.0], [4.0]]), ([[0, 0], [1]], [[1.0, 2.0], [4.0]])):
        assert run(ref, cells(sample(False), ids, energies))[0] == 2
        assert run(cells(sample(False), ids, energies), cells(sample(False), ids, energies))[0] == 2  # the same fault in both arms
    # An id that names no particle, also where the number means one in the reference.
    b = sample(False)
    b["reco/tracks"][1]["majority_particle_id"] = [2, 0]
    c = sample(True)
    c["reco/tracks"][1]["majority_particle_id"] = [2, 0]
    assert run(c, b)[0] == 2
    assert run(b, b)[0] == 2  # the same fault in both arms
    # The sign of a zero, with a moved link in the same cell: kept is right, lost is not.
    zero = cells(sample(True), [[1], [2]], [[-0.0], [4.0]])
    assert run(zero, cells(sample(False), [[0], [1]], [[-0.0], [4.0]]))[0] == 0
    assert run(zero, cells(sample(False), [[0], [1]], [[0.0], [4.0]]))[0] == 1
    # NaNs with other bits, and a lost sign next to a missing value.
    for u, v in ((NAN1, NAN2), ([None, -0.0], [None, 0.0])):
        a, b = sample(False), sample(False)
        a["reco/tracks"][1]["d0"], b["reco/tracks"][1]["d0"] = list(u), list(v)
        assert run(a, a)[0] == 0 and run(a, b)[0] == 1
    # Two particles with the same birth.
    a = sample(False)
    for c in ("time", "vx", "vy", "vz", "px", "py", "pz"):
        a["truth/particles"][0][c] = [0.0, 0.0]
    rc, o, log = run(a, a)
    assert rc == 0 and (o["particles"]["twins"], o["particles"]["ambiguous"], o["particles"]["twins_missing"]) == (1, 0, 0), log
    # Births that differ only in the bits of a NaN are not the same birth.
    a, b = sample(False), sample(False)
    a["truth/particles"][1]["time"], b["truth/particles"][1]["time"] = [0.0, NAN1[0]], [0.0, NAN2[0]]
    assert run(a, a)[0] == 0 and run(a, b)[0] == 1
    # A missing energy, the same in both arms.
    b = cells(sample(False), [[0], [1]], [[None], [4.0]])
    assert run(b, b)[0] == 2
    # 0.0 and -0.0 are not the same bits.
    a, b = cells(sample(False), [[0], [1]], [[0.0], [4.0]]), cells(sample(False), [[0], [1]], [[-0.0], [4.0]])
    assert run(a, b)[0] == 1
    # A daughter of the particle that the candidate lacks becomes a daughter of its parent.
    a, b = sample(True), sample(False)
    a["truth/particles"][1].update(parent_ids=[[], [0], [1]], daughter_ids=[[1], [2], []])
    rc, o, log = run(a, b)
    assert rc == 0 and o["columns"]["particles/daughter_ids"] == {"same": 1, "moved": 1} == o["columns"]["particles/parent_ids"], log
    # The end of a track, and a status that changes without it.
    def ends(s, x, status):
        for row in s["truth/particles"]:
            n = len(row["particle_id"])
            row.update({c: [0.0] * n for c in ("endpoint_y", "endpoint_z", "endpoint_px", "endpoint_py", "endpoint_pz")}, endpoint_x=[0.0] * n, simulator_status=[0] * n)
        s["truth/particles"][0].update(endpoint_x=x, simulator_status=status)
        return s
    ref = ends(sample(False), [0.0, 0.0], [0, 0])
    rc, o, log = run(ref, ends(sample(False), [3.0, 0.0], [5, 5]))  # particle 1 is the daughter of 0
    assert rc == 0 and o["particles"]["end_differs"] == 1 and o["columns"]["particles/simulator_status"] == {"same": 1, "stopped": 1}, log
    assert run(ref, ends(sample(False), [0.0, 3.0], [5, 0]))[0] == 1
    # Other events, or fewer.
    b = sample(False)
    b["reco/tracks"][1]["event_id"] = 7
    assert run(sample(False), b)[0] == 2
    b = sample(False)
    b["reco/tracks"].pop()
    assert run(sample(False), b)[0] == 2
    print("test_table_diff: passed")


if __name__ == "__main__":
    main()
