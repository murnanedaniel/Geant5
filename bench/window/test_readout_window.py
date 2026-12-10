#!/usr/bin/env python3
"""Tests of the readout window tool on a small made-up event. Run inside the image:

  stack/run_in_image.sh python3 bench/window/test_readout_window.py <path of readout_window>

Every test is a function test_*; the script ends with code 1 if one fails.
"""
import json
import os
import subprocess
import sys
import tempfile

import edm4hep
import podio
from podio import root_io

C = 299.792458
TMP = tempfile.mkdtemp(prefix="g5_window_test_")
TOOL = sys.argv[1] if len(sys.argv) > 1 else "readout_window"


def at(r, tret):
    """Position on the x axis at radius r (mm) and the global time (ns) with retarded time tret."""
    return (r, 0.0, 0.0), tret + r / C


def make(path, particles, trackers=(), cells=()):
    """particles: (r, tret, parents[, kinetic energy]); trackers: (r, tret, particle[, made by a secondary]); cells: (r, [(tret, energy, particle), ...])."""
    f = podio.Frame()
    mc = edm4hep.MCParticleCollection()
    ps = []
    for k, (r, tret, parents, *more) in enumerate(particles):
        p = mc.create()
        x, t = at(r, tret)
        p.setVertex(edm4hep.Vector3d(*x))
        p.setTime(t)
        p.setPDG(100 + k)
        p.setMass(0.0)
        e = more[0] if more else 1.0
        p.setMomentum(edm4hep.Vector3d(e, 0, 0))  # the kinetic energy, GeV
        p.setCreatedInSimulation(bool(parents))
        for q in parents:
            p.addToParents(ps[q])
            ps[q].addToDaughters(p)
        ps.append(p)
    th = edm4hep.SimTrackerHitCollection()
    for r, tret, o, *more in trackers:
        h = th.create()
        x, t = at(r, tret)
        h.setPosition(edm4hep.Vector3d(*x))
        h.setTime(t)
        h.setEDep(1e-5)
        h.setProducedBySecondary(bool(more and more[0]))
        h.setParticle(ps[o])
    ch, cc = edm4hep.SimCalorimeterHitCollection(), edm4hep.CaloHitContributionCollection()
    for k, (r, parts) in enumerate(cells):
        h = ch.create()
        x, _ = at(r, 0)
        h.setCellID(k + 1)
        h.setPosition(edm4hep.Vector3f(*x))
        h.setEnergy(sum(e for _, e, _ in parts))
        for tret, e, o in parts:
            c = cc.create()
            c.setTime(at(r, tret)[1])
            c.setEnergy(e)
            c.setParticle(ps[o])
            h.addToContributions(c)
    f.put_parameter("note", "kept")
    f.put(mc, "MCParticles")
    f.put(th, "Pixel")
    f.put(cc, "ECalContributions")
    f.put(ch, "ECal")
    w = root_io.Writer(path)
    w.write_frame(f, "events")
    g = podio.Frame()
    g.put_parameter("encoding", "system:8")
    w.write_frame(g, "metadata")
    w._writer.finish()


def run(name, *event, args=(), rc=0):
    src, dst, st = (os.path.join(TMP, name + s) for s in (".root", "_out.root", ".json"))
    make(src, *event)
    p = subprocess.run([TOOL, src, dst, "--stats", st, *args], capture_output=True, text=True)
    assert p.returncode == rc, (p.returncode, p.stdout, p.stderr)
    if rc:
        return p.stderr, None
    run.reader = root_io.Reader(dst)  # the frame needs its reader
    return run.reader.get("events")[0], json.load(open(st))


def test_tracker_hits_are_cut_on_retarded_time():
    # 10 m away the light needs 33 ns: the global time alone is past 25 ns for a hit that must stay
    f, s = run("trk", [(0, 0, [])], [(1000, 24.9, 0), (1000, 25.1, 0), (10000, 1.0, 0)])
    assert len(f.get("Pixel")) == 2 and s["tracker_hits_in"] == 3 and s["tracker_hits_out"] == 2


def test_window_is_an_option():
    f, _ = run("opt", [(0, 0, [])], [(1000, 24.9, 0), (1000, 49.9, 0), (1000, 50.1, 0)], args=("--window", "50"))
    assert len(f.get("Pixel")) == 2


def test_cell_energy_is_the_sum_inside_the_window():
    f, s = run("cell", [(0, 0, [])], (), [(1500, [(5, 1.0, 0), (30, 0.5, 0)]), (1500, [(40, 0.25, 0)]), (1500, [(1, 0.125, 0)])])
    c = f.get("ECal")
    assert [(h.getCellID(), h.getEnergy()) for h in c] == [(1, 1.0), (3, 0.125)]
    assert [len(h.getContributions()) for h in c] == [1, 1] and len(f.get("ECalContributions")) == 2
    assert s["cells_in"] == 3 and s["cells_out"] == 2 and s["contributions_out"] == 2


def test_late_particles_leave_and_links_stay_consistent():
    f, s = run("mc", [(0, 0, []), (1000, 30, [0]), (1000, 5, [0]), (1200, 31, [1])], [(1100, 6, 2)], [(1500, [(7, 1.0, 2)])])
    m = f.get("MCParticles")
    assert [p.getPDG() for p in m] == [100, 102]
    assert [d.getPDG() for d in m[0].getDaughters()] == [102] and [d.getPDG() for d in m[1].getParents()] == [100]
    assert f.get("Pixel")[0].getParticle().getPDG() == 102
    assert f.get("ECal")[0].getContributions()[0].getParticle().getPDG() == 102
    assert s["particles_reattached"] == 0 and s["hits_relinked"] == 0


def test_kept_child_of_a_removed_parent_goes_to_the_nearest_kept_ancestor():
    f, s = run("orphan", [(0, 0, []), (1000, 26, [0]), (1000, 27, [1]), (1000, 24, [2])])
    m = f.get("MCParticles")
    assert [p.getPDG() for p in m] == [100, 103] and s["particles_reattached"] == 1
    assert [q.getPDG() for q in m[1].getParents()] == [100] and [d.getPDG() for d in m[0].getDaughters()] == [103]


def test_kept_hit_of_a_removed_particle_goes_to_the_nearest_kept_ancestor():
    f, s = run("relink", [(0, 0, []), (1000, 26, [0])], [(1000, 24, 1)], [(1500, [(24, 1.0, 1)])])
    assert f.get("Pixel")[0].getParticle().getPDG() == 100 and s["hits_relinked"] == 2


def test_kept_hit_without_a_kept_ancestor_is_an_error():
    err, _ = run("nohome", [(1000, 26, [])], [(1000, 24, 0)], rc=1)
    assert "no kept ancestor" in err


def test_keep_rule_uses_the_hits_inside_the_window():
    slow = 0.01
    particles = [(0, 0, [], slow),          # 100 generator particle: always kept
                 (500, 5, [0], slow),       # 101 in the tracker, only a late hit: removed
                 (500, 5, [0], slow),       # 102 in the tracker, a hit inside: kept
                 (500, 5, [0], 0.2),        # 103 in the tracker, above 100 MeV: kept
                 (500, 5, [0], slow),       # 104 in the tracker, a contribution inside: kept
                 (500, 5, [0], slow),       # 105 in the tracker, only a hit of a secondary: removed, hit to 100
                 (1500, 5, [0], 0.2),       # 106 outside, above 100 MeV, no hit inside: removed
                 (1500, 5, [0], 0.2),       # 107 outside, above 100 MeV, a contribution inside: kept
                 (1500, 5, [0], slow),      # 108 outside, slow, a contribution inside: removed, contribution to 100
                 (1500, 5, [0], slow),      # 109 outside, slow, own tracker hit: kept
                 (500, 6, [1], 0.2)]        # 110 child of 101: kept, linked to 100
    hits = [(600, 40, 1), (600, 6, 2), (600, 7, 5, True), (600, 8, 9)]
    cells = [(1500, [(7, 1.0, 4), (8, 1.0, 7), (9, 1.0, 8)])]
    f, s = run("keep", particles, hits, cells, args=("--keep-rule",))
    m = f.get("MCParticles")
    assert [p.getPDG() for p in m] == [100, 102, 103, 104, 107, 109, 110], [p.getPDG() for p in m]
    assert s["particles_unsupported"] == 4 and s["particles_late"] == 0 and s["hits_of_late_particles"] == 0
    assert [h.getParticle().getPDG() for h in f.get("Pixel")] == [102, 100, 109]
    assert [c.getParticle().getPDG() for c in f.get("ECal")[0].getContributions()] == [104, 107, 100]
    assert [q.getPDG() for q in m[6].getParents()] == [100]
    f, s = run("birth", particles, hits, cells)  # the default, decision 0010: birth only
    assert len(f.get("MCParticles")) == 11 and s["particles_unsupported"] == 0


def test_nearest_ancestor_is_counted_in_generations():
    # 104 is late; its parents are 101 (late, child of 100) and 102 (kept). The parent 102 is nearer than the
    # grandparent 100, although 100 comes first in the record. 105 has the kept grandparents 102 and 100, at the
    # same distance: the first in the record is taken.
    particles = [(0, 0, []), (500, 30, [0]), (500, 5, []), (500, 30, [2]), (500, 31, [1, 2]), (500, 31, [3, 1])]
    f, s = run("near", particles, [(600, 6, 4), (600, 7, 5)])
    assert [h.getParticle().getPDG() for h in f.get("Pixel")] == [102, 100]
    assert s["particles_per_event"] == [2]
    assert s["hits_relinked"] == 2 and s["hits_owner_changed"] == 1 and s["hits_with_several_ancestors"] == 2


def test_parameters_and_other_categories_are_copied():
    f, _ = run("par", [(0, 0, [])])
    assert f.get_parameter("note") == "kept"
    assert run.reader.get("metadata")[0].get_parameter("encoding") == "system:8"


def test_applying_the_window_twice_changes_nothing():
    f, _ = run("twice", [(0, 0, []), (1000, 30, [0])], [(1000, 1, 0), (1000, 30, 1)], [(1500, [(5, 1.0, 0), (30, 0.5, 1)])])
    a, b = os.path.join(TMP, "twice_out.root"), os.path.join(TMP, "twice2.root")
    st = os.path.join(TMP, "twice2.json")
    subprocess.run([TOOL, a, b, "--stats", st], check=True, capture_output=True)
    s = json.load(open(st))
    assert all(s[k + "_in"] == s[k + "_out"] for k in ("particles", "tracker_hits", "cells", "contributions"))


def numbered(path, numbers):
    """One event per number, written in this order; event k holds k + 1 hits, two of them in reversed time order."""
    w = root_io.Writer(path)
    for copy, k in enumerate(numbers):
        f = podio.Frame()
        hd = edm4hep.EventHeaderCollection()
        hd.create().setEventNumber(k)
        mc = edm4hep.MCParticleCollection()
        mc.create().setPDG(1000 * copy + k)
        th = edm4hep.SimTrackerHitCollection()
        for j in range(k + 1):
            h = th.create()
            h.setTime(40.0 if j == 0 else 20.0 - j)
            h.setParticle(mc[0])
        for c, name in ((hd, "EventHeader"), (mc, "MCParticles"), (th, "Pixel")):
            f.put(c, name)
        f.put_parameter("note", str(k))
        w.write_frame(f, "events")
    w._writer.finish()


def ordered(name, numbers, *args):
    src, dst, st = (os.path.join(TMP, name + s) for s in (".root", "_out.root", ".json"))
    numbered(src, numbers)
    p = subprocess.run([TOOL, src, dst, "--stats", st, *args], capture_output=True, text=True)
    if p.returncode:
        return p.stderr, None
    ordered.reader = root_io.Reader(dst)
    ev = [(f.get("EventHeader")[0].getEventNumber(), f.get("MCParticles")[0].getPDG(), [h.getTime() for h in f.get("Pixel")], f.get_parameter("note"))
          for f in ordered.reader.get("events")]
    return ev, json.load(open(st))


def test_event_order_sorts_the_events_and_nothing_inside_them():
    ev, s = ordered("sort", [2, 0, 3, 1], "--event-order", "--no-window")
    assert [e[0] for e in ev] == [0, 1, 2, 3] and [e[1] for e in ev] == [1000, 3001, 2, 2003], ev
    assert ev[3][2] == [40.0, 19.0, 18.0, 17.0] and [e[3] for e in ev] == ["0", "1", "2", "3"]
    assert s["events"] == 4 and s["events_moved"] == 4 and s["events_repeated"] == 0 and s["window_ns"] is None
    ev, s = ordered("sortcut", [2, 0, 3, 1], "--event-order")
    assert [e[0] for e in ev] == [0, 1, 2, 3] and ev[3][2] == [19.0, 18.0, 17.0] and s["tracker_hits_out"] == 6
    ev, s = ordered("plain", [2, 0, 3, 1])
    assert [e[0] for e in ev] == [2, 0, 3, 1] and s["events_moved"] == 0


def test_event_order_keeps_the_first_copy_of_an_event():
    ev, s = ordered("twice_stored", [1, 1, 0, 0], "--event-order", "--no-window")
    assert [e[1] for e in ev] == [2000, 1] and s["events"] == 2 and s["events_repeated"] == 2


def test_event_order_refuses_a_gap_in_the_numbers():
    err, s = ordered("gap", [0, 1, 3], "--event-order")
    assert s is None and "not 0 to N - 1" in err


def test_no_window_refuses_a_window():
    for args in (("--window", "25", "--no-window"), ("--no-window", "--window", "25")):
        err, s = ordered("both", [0, 1], "--event-order", *args)
        assert s is None and "--no-window goes with none" in err, (args, err)


if __name__ == "__main__":
    bad = 0
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            try:
                v()
                print("ok  ", k)
            except Exception as e:  # noqa: BLE001
                bad += 1
                print("FAIL", k, repr(e)[:600])
    sys.exit(1 if bad else 0)
