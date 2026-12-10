#!/usr/bin/env python3
"""Size of the changes of a truth cut in the published tables (run in the image).

    cut_tables.py <scratch truth_cut dir>      (holding ref/parquet and cut/parquet, bench/jobs/truth_cut_role.sh)
"""
import glob, sys, numpy as np, pyarrow.parquet as pq, pyarrow.compute as pc
B = sys.argv[1]
def t(arm, name):
    return pq.read_table(sorted(glob.glob("%s/%s/parquet/*/%s/*.parquet" % (B, arm, name)))[0])
for name in ["particles", "tracker_simhits", "tracker_hits", "tracks", "truth_tracks", "calo_cells", "vertices"]:
    r, c = t("ref", name), t("cut", name)
    print("%-16s rows %d -> %d  columns %d" % (name, r.num_rows, c.num_rows, r.num_columns))
r, c = t("ref", "truth_tracks"), t("cut", "truth_tracks")
print("truth_tracks schema", r.schema.names[:12])
def flat(tab, col):
    x = tab.column(col)
    while str(x.type).startswith("list") or str(x.type).startswith("large_list"):
        x = pc.list_flatten(x)
    return np.asarray(x.combine_chunks().to_numpy(zero_copy_only=False))
for col in ["n_measurements", "n_holes", "chi2", "ndf"]:
    if col in r.schema.names:
        a, b = flat(r, col), flat(c, col)
        print("truth_tracks %-15s n %d -> %d  mean %.3f -> %.3f" % (col, len(a), len(b), np.nanmean(a), np.nanmean(b)))
r, c = t("ref", "calo_cells"), t("cut", "calo_cells")
print("cell contributions", len(flat(r, "contrib_energies")), "->", len(flat(c, "contrib_energies")),
      "energy sum", float(np.sum(flat(r, "contrib_energies"))), float(np.sum(flat(c, "contrib_energies"))))
r, c = t("ref", "vertices"), t("cut", "vertices")
for col in ["classification", "contamination", "truth_match_ratio"]:
    a, b = flat(r, col), flat(c, col)
    print("vertices", col, len(a), len(b), "differ", int(np.sum(a != b)) if len(a) == len(b) else "-")
