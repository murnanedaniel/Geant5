"""Which stored fit quantities mark the charged objects with a wrong momentum? Stock, 80 runs. flags.py <in.parquet> <out.json>"""
import json, sys
import pyarrow.parquet as pq
C = "run event_id e_pfo e_cluster p_true chi2 ndf n_meas n_outl_fit n_holes qop_fit err_qop".split()
d = pq.read_table(sys.argv[1], columns=C).to_pandas()
d["rel"] = d.err_qop / d.qop_fit.abs(); d["ex"] = d.e_pfo - d.p_true; d["pull"] = (1 / d.p_true - d.qop_fit.abs()) / d.err_qop
F = {"rel>0.10": d.rel > .10, "rel>0.15": d.rel > .15, "n_meas<10": d.n_meas < 10, "chi2/ndf>3": d.chi2 / d.ndf > 3, "holes>0": d.n_holes > 0,
     "outliers>0": d.n_outl_fit > 0, "clusters<0.3 E": d.e_cluster < .3 * d.e_pfo}
good = ((d.e_pfo / d.p_true - 1).abs() < .2) & (d.e_pfo > 1)
o = {"objects": len(d), "runs": int(d.run.nunique()), "events": int(d.run.nunique()) * 1280, "no_truth": int(d.p_true.isna().sum()), "no_fit": int(d.rel.isna().sum()),
     "good": int(good.sum()), "good_flagged_percent": {k: 100 * float(v[good].mean()) for k, v in F.items()}}
for e in (100, 300, 1000):
    b = d.ex > e; m = b & ~(d.rel > .15)
    o["excess>%d" % e] = {"objects": int(b.sum()), "events": int(d[b].groupby(["run", "event_id"]).ngroups), "excess_GeV_per_event": float(d.ex[b].sum() / o["events"]),
        "flagged": {k: int(v[b].sum()) for k, v in F.items()}, "median_rel": float(d.rel[b].median()), "missed_by_0.15": int(m.sum()),
        "missed_by_0.15_with_pull>5": int((m & (d.pull > 5)).sum())}
json.dump(o, open(sys.argv[2], "w"), indent=1); print(json.dumps(o, indent=1))
