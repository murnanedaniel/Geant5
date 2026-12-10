#!/usr/bin/env python3
"""One row per published table from the output of table_diff.py: columns that are the same in every event, columns that
differ, and the reason of each one that differs.

    diff_summary.py <table_diff.json> [more files ...]    files of separate events of one sample are added up
"""
import gzip
import json
import sys
from collections import defaultdict

REASONS = {
    "renumbered": "particles only in the reference: the particle ids shift",
    "subset": "particles only in the reference: their rows are missing, all other rows are the same",
    "moved": "link to a particle only in the reference: now to its nearest relative",
    "vertex": "truth vertex number lower by at most the number of particles only in the reference",
    "stopped": "other end point, end momentum or status of a particle",
    "DIFFERENT": "OPEN: no checked reason",
}


def reason(col, kind):
    return "vertex" if kind == "moved" and col == "truth_vertex_secondary" else kind


def main(files):
    events, particles, columns, entries = 0, defaultdict(int), defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for f in files:
        d = json.load((gzip.open if f.endswith('.gz') else open)(f, 'rt'))
        missing = [k for k in ("twins", "ambiguous", "twins_missing", "merged_cells") if k not in d["particles"]]
        if missing:
            sys.exit("%s was made by an older table_diff.py and has no %s" % (f, ", ".join(missing)))
        events += d["events"]
        for k, v in d["particles"].items():
            particles[k] += v
        for c, kinds in d["columns"].items():
            for k, v in kinds.items():
                columns[c][k] += v
        for x in d["listed"]:
            entries[x["table"] + "/" + x["column"]] += x.get("entries", 1)
    if any(sum(k.values()) != events for k in columns.values()):
        sys.exit("a column is missing in a part of the events")
    print("%d events; particles only in the reference %d, only in the candidate %d; particles with another end %d\n"
          % (events, particles["ref"], particles["cand"], particles["end_differs"]))
    print("%d cells in which deposits became one entry; %d groups of particles with the same birth in the reference; the candidate lacks some members of %d and all of %d\n"
          % (particles["merged_cells"], particles["twins"], particles["ambiguous"], particles["twins_missing"]))
    tables = defaultdict(dict)
    for c, kinds in columns.items():
        t, col = c.split("/", 1)
        tables[t][col] = kinds
    print("| Table | Same in every event | Differ | Reasons |\n|---|---|---|---|")
    total = [0, 0]
    for t in sorted(tables):
        by = defaultdict(list)
        differ = [c for c, k in tables[t].items() if set(k) != {"same"}]
        for c in differ:
            for k in tables[t][c]:
                if k != "same":
                    by[reason(c, k)].append(c)
        total = [total[0] + len(tables[t]) - len(differ), total[1] + len(differ)]
        print("| `%s` | %d | %d | %s |" % (t, len(tables[t]) - len(differ), len(differ),
              "; ".join("%s (%s)" % (REASONS[k], ", ".join("`%s`" % c for c in by[k])) for k in REASONS if k in by)))
    print("| all | %d | %d | |\n" % tuple(total))
    print("| Column that differs beyond a new numbering or a missing row | Events | Entries |\n|---|---|---|")
    for c, k in columns.items():
        n = sum(k.get(x, 0) for x in ("moved", "stopped", "DIFFERENT"))
        if n:
            print("| `%s` | %d | %s |" % (c, n, entries[c] if c in entries else "see the particles with another end"))
    return 1 if particles["cand"] or any("DIFFERENT" in k for k in columns.values()) else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
