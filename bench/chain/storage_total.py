#!/usr/bin/env python3
"""Compact copy of all tables with some tables in their new layouts, from the results of one probe job.

    storage_total.py <compact_ref.json> <table>=<result.json> ...     e.g. reco/calo_cells=calo_v2.json

The reference is the compact copy with the per-column choice (compact_copy.py --choose); each named table is replaced by the
stored size measured in its new layout (calo_probe.py). The position table of calo_cells is not counted (it is per geometry).
"""
import json
import sys


def main():
    ref = json.load(open(sys.argv[1]))
    ev = ref["events"]
    tables = {k: v["compact"] for k, v in ref["tables"].items()}
    total_ref = sum(tables.values())
    new = dict(tables)
    for arg in sys.argv[2:]:
        name, path = arg.split("=", 1)
        r = json.load(open(path))
        if r["events"] != ev or name not in tables:
            sys.exit("%s: %s events or table not in the reference" % (arg, r["events"]))
        new[name] = r["totals"]["stored"]
    total = sum(new.values())
    out = dict(events=ev, reference_mb_per_event=total_ref / ev / 1e6, new_mb_per_event=total / ev / 1e6,
               per_table_mb_per_event={k: [tables[k] / ev / 1e6, new[k] / ev / 1e6] for k in sorted(tables, key=lambda k: -tables[k])})
    print(json.dumps(out, indent=1))
    print("all tables, MB per event: reference %.3f, with %s in the new layouts %.3f (%.1f%%)"
          % (out["reference_mb_per_event"], ", ".join(a.split("=")[0] for a in sys.argv[2:]), out["new_mb_per_event"], 100 * (total / total_ref - 1)))


if __name__ == "__main__":
    sys.exit(main())
