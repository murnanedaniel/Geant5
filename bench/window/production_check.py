#!/usr/bin/env python3
"""Is a Geant4 file of the production configuration consistent? (docs/decisions/0011-late-track-limit.md, condition 3)

    production_check.py <worker dir> [more ...] [--json out.json]     a worker dir holds edm4hep.root and log.txt

Log: a limit of 25.5 ns with stopped tracks and late births, a readout window of 25 ns, a clean end.
File, for every event (retarded time t - |x|/c from the detector origin):
  - every tracker hit, muon hit and calorimeter contribution lies inside 25 ns and has exactly one particle of the event;
  - every one of these links carries the collection id that the file gives for MCParticles;
  - every particle is born inside 25 ns, and its parents and daughters are particles of the event;
  - every calorimeter cell has contributions, and its energy is their sum, rounded to the precision of the file;
  - fewer than 1% of the tracker hits were removed by the window. With late tracks tracked last instead of stopped it is about 8%.
Exit code 0 if all hold, 1 otherwise.
"""
import argparse
import json
import re
import sys

import awkward as ak
import numpy as np
import uproot

C = 299.792458
WINDOW = 25.0


def tau(t, x, y, z):
    return ak.values_astype(t, np.float64) - np.sqrt(ak.values_astype(x, np.float64) ** 2 + ak.values_astype(y, np.float64) ** 2 + ak.values_astype(z, np.float64) ** 2) / C


def check(d, tot, bad):
    def fail(what, n=1):
        if n:
            bad.append("%s: %s (%d)" % (d, what, n))
    log = open(d + "/log.txt", errors="replace").read()
    m = re.search(r"^G5_WINDOW limit_ns=([0-9.]+) .*stopped=(\d+) born_late=(\d+)", log, re.M)
    r = re.search(r"^G5_READOUT window_ns=([0-9.]+) .*tracker_hits_in=(\d+) tracker_hits_out=(\d+) .*lost_links=(\d+)", log, re.M)
    fail("no limit of 25.5 ns with stops and late births in the log", not (m and float(m[1]) == 25.5 and int(m[2]) > 0 and int(m[3]) > 0))
    fail("no window of 25 ns in the log", not (r and float(r[1]) == WINDOW and int(r[4]) == 0))
    fail("no clean end", not re.search(r"^G5_DDSIM_DONE rc=0 ", log, re.M))
    if r:
        tot["tracker_hits_in"] += int(r[2]); tot["tracker_hits_out"] += int(r[3])
    if m:
        tot["stopped"] += int(m[2]); tot["born_late"] += int(m[3])
    f = uproot.open(d + "/edm4hep.root")
    t = f["events"]
    get = lambda b: t[b].array()
    info = "events___CollectionTypeInfo/events___CollectionTypeInfo."
    ids = dict(zip(*[f["podio_metadata"][info + x].array()[0].tolist() for x in ("name", "collectionID")]))
    fail("collection ids that are not unique", int(len(set(ids.values())) != len(ids)))

    def links(branch, what):
        cid = get("%s/%s.collectionID" % (branch, branch))
        fail("%s with the id of another collection" % what, int(ak.sum(cid != ids["MCParticles"])))
        tot["links_with_checked_id"] += int(ak.sum(ak.num(cid)))
    top = [k for k in t.keys() if "/" not in k]
    n = ak.num(get("MCParticles/MCParticles.PDG"))
    tot["events"] += len(n); tot["particles"] += int(ak.sum(n))
    late = tau(get("MCParticles/MCParticles.time"), *[get("MCParticles/MCParticles.vertex." + a) for a in "xyz"]) > WINDOW
    fail("particles born past the window", int(ak.sum(late)))
    for rel in ("parents", "daughters"):
        idx = get("_MCParticles_%s/_MCParticles_%s.index" % (rel, rel))
        fail("%s that are no particle of the event" % rel, int(ak.sum((idx < 0) | (idx >= n))))
        links("_MCParticles_" + rel, rel)
        b, e = [get("MCParticles/MCParticles.%s_%s" % (rel, x)) for x in ("begin", "end")]
        fail("%s ranges outside the list" % rel, int(ak.sum((b > e) | (e > ak.num(idx)))))
        tot[rel] += int(ak.sum(ak.num(idx)))
    for col in top:
        kind = t[col].typename
        if kind == "vector<edm4hep::SimTrackerHitData>":
            p = get("_%s_particle/_%s_particle.index" % (col, col))
            x = tau(get("%s/%s.time" % (col, col)), *[get("%s/%s.position.%s" % (col, col, a)) for a in "xyz"])
            links("_%s_particle" % col, "%s: hits" % col)
            fail("%s: hits without one particle each" % col, int(ak.sum(ak.num(p) != ak.num(x))))
            fail("%s: hits of no particle of the event" % col, int(ak.sum((p < 0) | (p >= n))))
            fail("%s: hits past the window" % col, int(ak.sum(x > WINDOW)))
            tot["tracker_and_muon_hits"] += int(ak.sum(ak.num(x)))
        elif kind == "vector<edm4hep::SimCalorimeterHitData>":
            cc = col + "Contributions"
            p = get("_%s_particle/_%s_particle.index" % (cc, cc))
            e, tm = get("%s/%s.energy" % (cc, cc)), get("%s/%s.time" % (cc, cc))
            b, en = [get("%s/%s.contributions_%s" % (col, col, s)) for s in ("begin", "end")]
            cell = get("%s/%s.energy" % (col, col))
            pos = [get("%s/%s.position.%s" % (col, col, a)) for a in "xyz"]
            links("_%s_particle" % cc, "%s: contributions" % col)
            fail("%s: contributions without one particle each" % col, int(ak.sum(ak.num(p) != ak.num(e))))
            fail("%s: contributions of no particle of the event" % col, int(ak.sum((p < 0) | (p >= n))))
            # Every contribution belongs to exactly one cell: the ranges are consecutive and cover the list.
            cnt = en - b
            fail("%s: cells without a contribution" % col, int(ak.sum(cnt <= 0)))
            fail("%s: contributions not shared out among the cells" % col, int(ak.sum(ak.sum(cnt, axis=1) != ak.num(e))) + int(ak.sum(b[:, 1:] != en[:, :-1])) + int(ak.sum(ak.firsts(b) != 0)))
            for i in range(len(n)):  # per event: sum in double in the order of the file, then rounded, as the window does
                ei, ci = np.asarray(e[i], dtype=np.float64), np.asarray(cnt[i])
                if not len(ci) or ci.min() <= 0 or ci.sum() != len(ei):
                    continue
                start = np.concatenate([[0], np.cumsum(ci)[:-1]])
                # sequential sums cell by cell, without a Python loop over the contributions of all cells
                order = np.repeat(np.arange(len(ci)), ci)
                s = np.zeros(len(ci)); width = int(ci.max()); off = np.arange(len(ei)) - start[order]
                for k in range(width):
                    sel = off == k
                    s[order[sel]] += ei[sel]
                fail("%s: cells whose energy is not the sum of their contributions" % col, int((s.astype(np.float32).tobytes() != np.asarray(cell[i]).astype(np.float32).tobytes()) and (s.astype(np.float32) != np.asarray(cell[i])).sum()))
                x = np.asarray(tm[i], dtype=np.float64) - np.repeat(np.sqrt(sum(np.asarray(q[i], dtype=np.float64) ** 2 for q in pos)), ci) / C
                fail("%s: contributions past the window" % col, int((x > WINDOW).sum()))
            tot["cells"] += int(ak.sum(ak.num(cell))); tot["contributions"] += int(ak.sum(ak.num(e)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    tot = dict.fromkeys(["events", "particles", "parents", "daughters", "tracker_and_muon_hits", "cells", "contributions", "links_with_checked_id", "tracker_hits_in", "tracker_hits_out", "stopped", "born_late"], 0)
    bad = []
    for d in a.dirs:
        check(d, tot, bad)
    removed = 100.0 * (1 - tot["tracker_hits_out"] / max(1, tot["tracker_hits_in"]))
    tot["tracker_hits_removed_by_the_window_percent"] = removed
    if not removed < 1.0:
        bad.append("the window removed %.2f%% of the tracker hits: were late tracks stopped?" % removed)
    if not all(tot[k] for k in ("events", "particles", "tracker_and_muon_hits", "cells", "contributions")):
        bad.append("an empty category")
    print(json.dumps(tot)); [print("FAIL", b) for b in bad[:40]]
    print("verdict: %s" % ("FAIL, %d findings" % len(bad) if bad else "PASS"))
    if a.json:
        json.dump({"totals": tot, "failures": bad, "dirs": a.dirs}, open(a.json, "w"), indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
