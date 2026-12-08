#!/usr/bin/env python3
"""Physics gate, part 1: bit identity of two ddsim runs, event by event.

  python3 bench/gate/bitwise.py fingerprint run.root -o run.fingerprint.json
  python3 bench/gate/bitwise.py merge a.fp.json b.fp.json ... -o sample.fingerprint.json
  python3 bench/gate/bitwise.py compare reference.root candidate.root [--json report.json]

A fingerprint holds one SHA-256 per event and collection, computed over the raw bytes of
every stored field (hits, calorimeter deposits and their contributions, particles, and the
links between them). The only field left out is the wall-clock time stamp of the event header. Two runs are bit-identical when every event has the same fingerprint
for every collection. Events are matched by event number, so the order in which threads
finished them does not matter. Either side of `compare` can be a ROOT file or a fingerprint,
which lets a reference be kept as a small JSON file.

An event that is stored more than once in a file is reported (`duplicate_entries`). The
first copy is used; collections in which a later copy differs from the first are listed.

Exit code of `compare`: 0 identical, 1 different.
"""
import argparse
import hashlib
import json
import sys

EVENT_NUMBER = "EventHeader/EventHeader.eventNumber"
# Fields that describe the run, not the physics of an event.
SKIP_COLLECTIONS = ("GPIntKeys", "GPIntValues", "GPFloatKeys", "GPFloatValues", "GPDoubleKeys", "GPDoubleValues",
                    "GPStringKeys", "GPStringValues")
# Wall-clock time at which the event was written; differs between any two runs.
SKIP_LEAVES = ("EventHeader.timeStamp",)


def kind_of(name, typename):
    t = typename
    if "SimTrackerHit" in t:
        return "tracker hits"
    if "SimCalorimeterHit" in t:
        return "calorimeter hits"
    if "CaloHitContribution" in t:
        return "calorimeter deposits"
    if "MCParticle" in t:
        return "particles"
    if "ObjectID" in t:
        return "links"
    return "other"


def _leaf_event_bytes(branch, entry_start, entry_stop):
    """List of bytes objects, one per entry, for a leaf branch."""
    import awkward as ak
    import numpy as np
    arr = branch.array(entry_start=entry_start, entry_stop=entry_stop)
    n = entry_stop - entry_start
    try:
        if arr.ndim == 1:
            flat = ak.to_numpy(arr)
            return [flat[i:i + 1].tobytes() for i in range(n)]
        if arr.ndim == 2:
            counts = ak.to_numpy(ak.num(arr, axis=1))
            flat = ak.to_numpy(ak.flatten(arr, axis=1))
            if flat.dtype.kind in "iufb":
                offs = np.concatenate([[0], np.cumsum(counts)])
                return [flat[offs[i]:offs[i + 1]].tobytes() for i in range(n)]
    except Exception:
        pass
    return [json.dumps(ak.to_list(arr[i]), sort_keys=True).encode() for i in range(n)]


def fingerprint(path, chunk=64):
    import numpy as np
    import uproot
    with uproot.open(path) as f:
        t = f["events"]
        n = t.num_entries
        evnum = np.array([int(x[0]) for x in t[EVENT_NUMBER].array(library="np")], dtype=np.int64)
        collections = {}
        leaves = {}
        for b in t.branches:
            if b.name in SKIP_COLLECTIONS:
                continue
            collections[b.name] = kind_of(b.name, b.typename)
            subs = b.branches
            leaves[b.name] = sorted((s for s in subs if s.name not in SKIP_LEAVES), key=lambda s: s.name) if subs else [b]
        per_entry = [dict() for _ in range(n)]
        for name, lv in leaves.items():
            hashers = [hashlib.sha256() for _ in range(n)]
            for leaf in lv:
                tag = leaf.name.encode()
                for start in range(0, n, chunk):
                    stop = min(n, start + chunk)
                    for i, raw in enumerate(_leaf_event_bytes(leaf, start, stop)):
                        h = hashers[start + i]
                        h.update(tag)
                        h.update(len(raw).to_bytes(8, "little"))
                        h.update(raw)
            for i in range(n):
                per_entry[i][name] = hashers[i].hexdigest()
    # An event number can be stored more than once (the serial run manager of the stock image
    # writes every event twice). The first copy is the event; later copies are counted, and
    # collections in which a later copy differs from the first are listed.
    events = {}
    duplicates = 0
    mismatch = {}
    for i in range(n):
        key = str(int(evnum[i]))
        if key in events:
            duplicates += 1
            for c, h in per_entry[i].items():
                if events[key].get(c) != h:
                    mismatch[c] = mismatch.get(c, 0) + 1
        else:
            events[key] = per_entry[i]
    return {"schema": "geant5-fingerprint/1", "source": str(path), "entries": int(n), "duplicate_entries": duplicates,
            "duplicate_copies_differing_by_collection": mismatch, "collections": collections, "events": events}


def _order(key):
    """Sort key for event keys: plain event numbers, or 'file:event' in merged fingerprints."""
    return tuple(int(x) for x in str(key).split(":"))


def merge(fingerprints):
    """One fingerprint for a sample of several files. Events are keyed 'file index:event number',
    since event numbers can repeat between the files of a sample."""
    out = {"schema": "geant5-fingerprint/1", "source": [f["source"] for f in fingerprints], "entries": 0,
           "duplicate_entries": 0, "duplicate_copies_differing_by_collection": {}, "collections": {}, "events": {}}
    for i, f in enumerate(fingerprints):
        out["entries"] += f["entries"]
        out["duplicate_entries"] += f["duplicate_entries"]
        out["collections"].update(f["collections"])
        for k, v in f.get("duplicate_copies_differing_by_collection", {}).items():
            d = out["duplicate_copies_differing_by_collection"]
            d[k] = d.get(k, 0) + v
        for ev, h in f["events"].items():
            out["events"]["%d:%s" % (i, ev)] = h
    return out


def load(path):
    if str(path).endswith(".json"):
        with open(path) as f:
            return json.load(f)
    return fingerprint(path)


def compare(a, b):
    ea, eb = a["events"], b["events"]
    common = sorted(set(ea) & set(eb), key=_order)
    only_a = sorted(set(ea) - set(eb), key=_order)
    only_b = sorted(set(eb) - set(ea), key=_order)
    names = sorted(set(a["collections"]) | set(b["collections"]))
    per_coll = {}
    differing_events = []
    for ev in common:
        diff = [c for c in names if ea[ev].get(c) != eb[ev].get(c)]
        if diff:
            differing_events.append(ev)
            for c in diff:
                per_coll[c] = per_coll.get(c, 0) + 1
    by_kind = {}
    for c, n in per_coll.items():
        k = a["collections"].get(c) or b["collections"].get(c)
        by_kind[k] = max(by_kind.get(k, 0), n)
    return {
        "identical": not differing_events and not only_a and not only_b and bool(common),
        "events_compared": len(common),
        "events_differing": len(differing_events),
        "first_differing_events": differing_events[:20],
        "events_only_in_reference": len(only_a),
        "events_only_in_candidate": len(only_b),
        "collections_compared": len(names),
        "differing_events_by_collection": dict(sorted(per_coll.items())),
        "max_differing_events_by_kind": by_kind,
        "duplicate_entries": [a.get("duplicate_entries", 0), b.get("duplicate_entries", 0)],
        "duplicate_copies_differing_by_collection": [a.get("duplicate_copies_differing_by_collection", {}),
                                                     b.get("duplicate_copies_differing_by_collection", {})],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fingerprint")
    p.add_argument("file")
    p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("merge", help="merge the fingerprints of the files of one sample, in the order given")
    p.add_argument("fingerprints", nargs="+")
    p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("compare")
    p.add_argument("reference")
    p.add_argument("candidate")
    p.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "fingerprint":
        fp = fingerprint(a.file)
        with open(a.out, "w") as f:
            json.dump(fp, f)
        print("%s: %d entries, %d events, %d duplicate entries, %d collections"
              % (a.file, fp["entries"], len(fp["events"]), fp["duplicate_entries"], len(fp["collections"])))
        return 0
    if a.cmd == "merge":
        fps = []
        for path in a.fingerprints:
            with open(path) as f:
                fps.append(json.load(f))
        m = merge(fps)
        with open(a.out, "w") as f:
            json.dump(m, f)
        print("%d files, %d events, %d duplicate entries -> %s" % (len(fps), len(m["events"]), m["duplicate_entries"], a.out))
        return 0
    rep = compare(load(a.reference), load(a.candidate))
    rep["reference"], rep["candidate"] = a.reference, a.candidate
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))
    print("BIT-IDENTICAL" if rep["identical"] else "DIFFERENT")
    return 0 if rep["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
