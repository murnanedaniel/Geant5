#!/usr/bin/env python3
"""Compact table of gate results: grid_table.py name=result.json ..."""
import json, sys
KEYS = ["tracker_simhits", "tracker_simhit_de", "tracker_hits", "tracker_hit_channels", "tracks", "particles", "calo_cells",
        "calo_energy", "calo_energy_det10", "calo_clusters", "pfos", "pfo_energy_photon", "pfos_neutral_hadron"]
cols = []
for a in sys.argv[1:]:
    name, path = a.split("=")
    d = json.load(open(path))
    q = d["quantities"] if isinstance(d.get("quantities"), dict) else {x["quantity"]: x for x in d["quantities"]}
    cols.append((name, q, d))
print("| quantity | " + " | ".join(n for n, _, _ in cols) + " |")
print("|---|" + "---|" * len(cols))
for k in KEYS:
    row = []
    for _, q, _ in cols:
        x = q[k]
        row.append("%+.2f (%.2f) %s" % (100 * x["rel_diff"], 100 * x["std_err"], x["verdict"][:4]))
    print("| %s | " % k + " | ".join(row) + " |")
row = []
for _, q, d in cols:
    v = [x["verdict"] for x in q.values()]
    row.append("%d id, %d pass, %d fail, %d unres" % (v.count("identical"), v.count("pass"), v.count("fail"), v.count("unresolved")))
print("| all 66 | " + " | ".join(row) + " |")
