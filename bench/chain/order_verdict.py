#!/usr/bin/env python3
"""Verdict of the chain check on reordered hits (bench/jobs/order_chain.sh, decision 0008).

    order_verdict.py <order_chain result dir> --runs N --events E [--json out.json]

Reads the two fingerprints (fp_ref.json.gz, fp_cand.json.gz), the stage records (<stage>_<arm>.json) and the
input rewrite logs (unique_<arm>.txt) of one check, and passes only if all of these hold:
  - both arms rewrote N inputs with E events each, with the event numbers expected for each run;
  - every stage ended well for every unit in both arms (tracking, Pandora, tables: N units; packaging: 1);
  - both fingerprints hold the same files, the expected outputs of every run and the published tables;
  - every item that differs is on the allow list: the Geant4 collections under test (MuonEndcapHits and its
    particle links), the wall-clock time stamp of the event header, and the run metadata string, and only in
    the files that carry the Geant4 collections through (edm4hep.root, sim_with_tracks.root, reco_edm4hep.root).
Every differing item is checked, not a sample. Exit 0 if the check passes, 1 if not.
"""
import argparse
import gzip
import json
import os
import re
import sys

CARRY = ("edm4hep.root", "sim_with_tracks.root", "reco_edm4hep.root")
ALLOWED = [
    r"^events:MuonEndcapHits(/.*)?$",
    r"^events:_MuonEndcapHits_particle(/.*)?$",
    r"^events:EventHeader$",
    r"^events:EventHeader/EventHeader\.timeStamp$",
    r"^runs:GPStringValues$",
    r"^configuration_metadata:GPStringValues$",
]
# Outputs every run must have (the v23 stages); the published tables are checked by count.
RUN_OUTPUTS = ["edm4hep.root", "sim_with_tracks.root", "reco_edm4hep.root", "measurements.root", "particles.root",
               "tracksummary_ambi.root", "tracksummary_truth.root", "performance_vertexing.root"]
RUN_TABLES = ["tracker_hits", "tracker_simhits", "tracks", "truth_tracks", "particles",
              "calo_cells", "calo_clusters", "pfos", "particles_full", "generator_particles"]
PUBLISHED = 10


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fingerprint import items  # noqa: E402  the flattening the comparison of fingerprint.py uses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--runs", type=int, default=32)
    ap.add_argument("--events", type=int, default=8)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    fail = []
    rep = {"dir": a.dir}

    # 1. Inputs: N files per arm, E events each, event numbers w*E ... w*E+E-1.
    for arm in ("ref", "cand"):
        got = {}
        for line in open(os.path.join(a.dir, "unique_%s.txt" % arm)):
            m = re.match(r"^(\S+)/runs/(\d+)/edm4hep\.root: (\d+) events of (\d+) entries(?:, events (\d+)-(\d+))?", line)
            if m:
                got[int(m.group(2))] = (int(m.group(3)), m.group(5), m.group(6))
        bad = [w for w in range(a.runs) if w not in got or got[w][0] != a.events
               or (got[w][1] is not None and (int(got[w][1]), int(got[w][2])) != (w * a.events, w * a.events + a.events - 1))]
        rep["inputs_" + arm] = {"files": len(got), "bad": bad,
                                "event_ranges_checked": all(v[1] is not None for v in got.values())}
        if bad:
            fail.append("inputs %s: runs %s" % (arm, bad[:8]))

    # 2. Stages: every unit ended well.
    for s, n in (("digi", a.runs), ("pandora", a.runs), ("tables", a.runs), ("package", 1)):
        for arm in ("ref", "cand"):
            try:
                r = json.load(open(os.path.join(a.dir, "%s_%s.json" % (s, arm))))
                ok = r.get("units_ok")
            except (OSError, ValueError):
                ok = None
            rep["%s_%s_units_ok" % (s, arm)] = ok
            if ok != n:
                fail.append("stage %s %s: %s of %d units ok" % (s, arm, ok, n))

    # 3. Inventory and content.
    fr = json.load(gzip.open(os.path.join(a.dir, "fp_ref.json.gz")))["files"]
    fc = json.load(gzip.open(os.path.join(a.dir, "fp_cand.json.gz")))["files"]
    if set(fr) != set(fc):
        fail.append("file sets differ: %d only in ref, %d only in cand" % (len(set(fr) - set(fc)), len(set(fc) - set(fr))))
    for w in range(a.runs):
        for o in RUN_OUTPUTS:
            if "runs/%d/%s" % (w, o) not in fr:
                fail.append("missing runs/%d/%s" % (w, o))
        for t in RUN_TABLES:
            if not any(k.startswith("runs/%d/%s/" % (w, t)) for k in fr):
                fail.append("missing runs/%d/%s" % (w, t))
    pub = [k for k in fr if k.startswith("parquet/")]
    if len(pub) != PUBLISHED:
        fail.append("published tables: %d of %d" % (len(pub), PUBLISHED))
    unreadable = sum(1 for f in fr for v in items(fr[f]).values() if v == "unreadable")
    if unreadable:
        fail.append("%d unreadable items" % unreadable)

    allowed = [re.compile(p) for p in ALLOWED]
    diff_files = {}
    bad_items = []
    for f in sorted(set(fr) & set(fc)):
        ri, ci = items(fr[f]), items(fc[f])
        d = sorted(k for k in set(ri) | set(ci) if ri.get(k) != ci.get(k))
        if not d:
            continue
        diff_files[f] = d
        carry = os.path.basename(f) in CARRY
        for k in d:
            if not (carry and any(p.match(k) for p in allowed)):
                bad_items.append((f, k))
    rep["files"] = len(fr)
    rep["files_differing"] = len(diff_files)
    rep["differing_items"] = sorted({k for d in diff_files.values() for k in d})
    rep["not_allowed"] = bad_items[:50]
    rep["n_not_allowed"] = len(bad_items)
    pq = [f for f in fr if fr[f].get("kind") == "parquet"]
    rep["parquet_files"] = len(pq)
    rep["parquet_byte_identical"] = sum(1 for f in pq if fr[f].get("file_sha") == fc.get(f, {}).get("file_sha"))
    rep["published_byte_identical"] = sum(1 for f in pub if fr[f].get("file_sha") == fc.get(f, {}).get("file_sha"))
    if rep["published_byte_identical"] != PUBLISHED:
        fail.append("published tables byte-identical: %d of %d" % (rep["published_byte_identical"], PUBLISHED))
    if bad_items:
        fail.append("%d differing items outside the allow list, first %s" % (len(bad_items), bad_items[:3]))
    rep["failures"] = fail
    rep["pass"] = not fail
    print("order chain verdict: %s" % ("PASS" if not fail else "FAIL"))
    print("files %d, differing %d (all in %s), differing items: %s" % (
        len(fr), len(diff_files), sorted({os.path.basename(f) for f in diff_files}), rep["differing_items"]))
    print("parquet byte-identical %d of %d, published %d of %d" % (
        rep["parquet_byte_identical"], len(pq), rep["published_byte_identical"], PUBLISHED))
    for x in fail:
        print("  FAIL:", x)
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1)
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
