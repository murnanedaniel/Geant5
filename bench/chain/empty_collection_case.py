#!/usr/bin/env python3
"""The table converters on files where one calorimeter collection is empty in the first 64 events.

    empty_collection_case.py make <Pandora slice with the simulated event> <dir>
    empty_collection_case.py convert <scripts/postprocessing of a checkout> <tag> <dir>
    empty_collection_case.py compare <dir> <tag> <tag>... [--json out]

make writes one file per calorimeter collection. In its first 64 events the digitised collection and its links are
cleared, and the clusters lose their hits of that collection. All other events are unchanged. compare takes the
first tag as the reference, and counts the cluster hits with id 0.
"""
import json
import os
import sys

LINKS = {"digiECalBarrelCollection": "digiLinkCaloHitECALBarrel", "digiECalEndcapCollection": "digiLinkCaloHitECALEndcap",
         "digiHCalBarrelCollection": "digiLinkCaloHitHCALBarrel", "digiHCalEndcapCollection": "digiLinkCaloHitHCALEndcap"}
SIM = ("ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection")
EMPTY = 64


def make(src, out):
    import ROOT
    f = ROOT.TFile.Open(src)
    t = f.Get("events")
    sys.path.insert(0, os.environ["CONVERTERS"])
    import convert_calo_digi
    import convert_pfos
    names = set(b.split("/")[0] for b in convert_pfos.branches() + convert_calo_digi.digi_branches()
                + convert_calo_digi.sim_branches()) | {"EventHeader"}
    t.SetBranchStatus("*", 0)
    for n in sorted(names):
        t.SetBranchStatus(n + "*", 1)
    clu = convert_pfos.CLU
    for digi, link in LINKS.items():
        path = os.path.join(out, "empty_%s.root" % digi)
        g = ROOT.TFile(path, "RECREATE")
        new = t.CloneTree(0)
        removed = kept = 0
        for i in range(t.GetEntries()):
            t.GetEntry(i)
            ids = getattr(t, "_%s_from" % link)
            hits, clusters = getattr(t, "_%s_hits" % clu), getattr(t, clu)
            cid = ids[0].collectionID if ids.size() else None
            if i < EMPTY:
                left = type(hits)()
                for c in clusters:
                    b = left.size()
                    for k in range(c.hits_begin, c.hits_end):
                        if hits[k].collectionID == cid:
                            removed += 1
                        else:
                            left.push_back(hits[k])
                    c.hits_begin, c.hits_end = b, left.size()
                hits.assign(left.begin(), left.end())
                for n in (digi, "_%s_from" % link, "_%s_to" % link):
                    getattr(t, n).clear()
            else:
                kept += sum(1 for h in hits if h.collectionID == cid)
            new.Fill()
        g.Write()
        g.Close()
        print("%s: %d events, %d cluster hits removed before event %d, %d left after it"
              % (path, t.GetEntries(), removed, EMPTY, kept), flush=True)


def convert(code, tag, out):
    sys.path.insert(0, code)
    import convert_calo_digi
    import convert_pfos
    from pathlib import Path
    for digi in LINKS:
        src = Path(out) / ("empty_%s.root" % digi)
        o = lambda t: Path(out) / ("%s.%s.%s.parquet" % (tag, digi, t))
        convert_pfos.convert_file(src, o("pfos"), o("calo_clusters"))
        convert_calo_digi.convert_file(src, o("calo_cells"))


def compare(out, ref, *tags):
    import numpy as np
    import pyarrow.parquet as pq
    res = {}
    for digi in LINKS:
        read = lambda tag, t: pq.read_table(os.path.join(out, "%s.%s.%s.parquet" % (tag, digi, t)))
        for tag in (ref,) + tags:
            r = res.setdefault(tag, {})[digi] = {}
            for t in ("pfos", "calo_clusters", "calo_cells"):
                a, b = read(ref, t), read(tag, t)
                r[t] = [c for c in a.column_names if not a.column(c).combine_chunks().equals(b.column(c).combine_chunks())] \
                    if a.column_names == b.column_names else "other columns"
            ids = read(tag, "calo_clusters").column("cell_ids").combine_chunks().flatten().flatten().to_numpy()
            r["cluster_hits"], r["id_0"] = len(ids), int(np.sum(ids == 0))
            print("%-8s %-26s cluster hits %8d, with id 0 %8d, columns that differ from %s: %s" % (
                tag, digi, len(ids), r["id_0"], ref, {t: r[t] for t in ("pfos", "calo_clusters", "calo_cells") if r[t]} or "none"))
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    js = a.pop(a.index("--json") + 1) if "--json" in a else None
    a = [x for x in a if x != "--json"]
    r = {"make": make, "convert": convert, "compare": compare}[a[0]](*a[1:])
    if js:
        json.dump(r, open(js, "w"), indent=1)
