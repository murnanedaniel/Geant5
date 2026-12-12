#!/usr/bin/env python3
"""Compact copy of all tables with calo_cells and truth/particles in their new layouts, from the results of one probe job.

    storage_total.py <compact_ref.json> <calo_v2.json> <particles_v2.json>

The reference is the compact copy with the per-column choice (compact_copy.py --choose); the two tables are replaced by the
stored size measured in the new layouts (calo_probe.py). The position table of calo_cells is not counted (it is per geometry).
"""
import json
import sys


def main():
    ref, calo, part = (json.load(open(p)) for p in sys.argv[1:4])
    ev = ref["events"]
    if calo["events"] != ev or part["events"] != ev:
        sys.exit("results cover different events: %s %s %s" % (ev, calo["events"], part["events"]))
    tables = {k: v["compact"] for k, v in ref["tables"].items()}
    total_ref = sum(tables.values())
    new = dict(tables)
    new["reco/calo_cells"] = calo["totals"]["stored"]
    new["truth/particles"] = part["totals"]["stored"]
    total = sum(new.values())
    out = dict(events=ev, reference_mb_per_event=total_ref / ev / 1e6, new_mb_per_event=total / ev / 1e6,
               per_table_mb_per_event={k: [tables[k] / ev / 1e6, new[k] / ev / 1e6] for k in sorted(tables, key=lambda k: -tables[k])})
    print(json.dumps(out, indent=1))
    print("all tables, MB per event: reference %.3f, with calo_cells and truth/particles in the new layouts %.3f (%.1f%%)"
          % (out["reference_mb_per_event"], out["new_mb_per_event"], 100 * (total / total_ref - 1)))


if __name__ == "__main__":
    sys.exit(main())
