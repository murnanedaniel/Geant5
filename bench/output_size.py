#!/usr/bin/env python3
"""Output bytes per event by collection, for one or more EDM4hep files.

  python3 bench/output_size.py run1.root [run2.root ...] --result output_size.json

A collection is counted together with its link branches (`_Name_*`). Sizes are the
compressed bytes on disk and the uncompressed bytes, divided by the number of distinct
events. Entries that repeat an event number are counted and reported.
"""
import argparse
import json
import os
import sys


def measure(paths):
    import numpy as np
    import uproot
    coll = {}
    entries = 0
    unique = 0
    file_bytes = 0
    for path in paths:
        file_bytes += os.path.getsize(path)
        with uproot.open(path) as f:
            t = f["events"]
            entries += t.num_entries
            ev = [int(x[0]) for x in t["EventHeader/EventHeader.eventNumber"].array(library="np")]
            unique += len(set(ev))
            names = [b.name for b in t.branches]
            for b in t.branches:
                owner = b.name
                if b.name.startswith("_"):
                    # link or vector-member branch: _<Collection>_<member>
                    cands = [n for n in names if not n.startswith("_") and b.name.startswith("_" + n + "_")]
                    owner = max(cands, key=len) if cands else b.name
                elif b.name.startswith("GP"):
                    owner = "event parameters"
                leaves = b.branches or [b]
                c = coll.setdefault(owner, {"type": "", "compressed": 0, "uncompressed": 0})
                if not b.name.startswith("_") and not b.name.startswith("GP"):
                    c["type"] = b.typename.replace("vector<edm4hep::", "").replace("Data>", "")
                c["compressed"] += sum(x.compressed_bytes for x in leaves)
                c["uncompressed"] += sum(x.uncompressed_bytes for x in leaves)
    n = max(1, unique)
    rows = [{"collection": k, "type": v["type"], "compressed_kb_per_event": round(v["compressed"] / n / 1e3, 2),
             "uncompressed_kb_per_event": round(v["uncompressed"] / n / 1e3, 2)} for k, v in coll.items()]
    rows.sort(key=lambda r: -r["compressed_kb_per_event"])
    total = sum(v["compressed"] for v in coll.values())
    for r in rows:
        r["share"] = round(r["compressed_kb_per_event"] * 1e3 * n / total, 4) if total else 0
    by_type = {}
    for r in rows:
        by_type[r["type"] or "other"] = round(by_type.get(r["type"] or "other", 0) + r["compressed_kb_per_event"], 2)
    return {"schema": "geant5-output-size/1", "files": [str(p) for p in paths], "entries": entries,
            "distinct_events": unique, "duplicate_entries": entries - unique,
            "file_mb_per_distinct_event": round(file_bytes / n / 1e6, 3),
            "file_mb_per_entry": round(file_bytes / max(1, entries) / 1e6, 3),
            "branch_mb_per_event_compressed": round(total / n / 1e6, 3),
            "by_collection": rows, "by_type_kb_per_event": by_type,
            "note": "per-event figures divide by distinct events; with duplicate entries they count every copy"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--result")
    a = ap.parse_args(argv)
    res = measure(a.files)
    for k in ("slurm_job_id", "git_commit", "image_digest", "host"):
        res[k] = os.environ.get({"slurm_job_id": "SLURM_JOB_ID", "git_commit": "G5_GIT_COMMIT",
                                 "image_digest": "G5_IMAGE_DIGEST", "host": "G5_HOST"}[k])
    if a.result:
        with open(a.result, "w") as f:
            json.dump(res, f, indent=1)
    print("%d entries, %d distinct events, %.3f MB per entry on disk" % (res["entries"], res["distinct_events"],
                                                                        res["file_mb_per_entry"]))
    for r in res["by_collection"]:
        print("  %-36s %-22s %9.1f kB/event  %5.1f%%" % (r["collection"], r["type"], r["compressed_kb_per_event"],
                                                        100 * r["share"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
