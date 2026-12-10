"""Bound on what sorting can gain: the standard errors of null field - stock on batch 2, with the variance of the event numbering taken out.
Numbering variance: two attempts with identical Geant4 events (b02, b02r). The same noise sits in both samples of the gate. Means only (rate
quantities and residual widths are treated as means of the stored per-event values)."""
import glob, os, sys
import numpy as np, pandas as pd
B = "results/window/gate_null/"
L = lambda d, rs=(1024,1026,1028,1030,1032,1034): pd.concat([pd.read_parquet("%s/run_%d.parquet" % (d, r)) for r in rs]).set_index(["run", "gen_event"]).sort_index()
x, y, ref = L(B+"b02/summaries_cand"), L(B+"b02r/summaries_cand"), L(os.environ["G5_WINDOW_REF_SUMMARIES"])
ev = pd.DataFrame({"t": y.event_id, "o": x.event_id, "r": ref.event_id})
print("share of events with another number: b02/b02r %.3f, b02r/reference %.3f" % ((ev.t != ev.o).mean(), (ev.t != ev.r).mean()))
N, full = len(ref), 102400
rows = []
for c in ref.columns:
    if c in ("event_id", "gen_file") or not np.issubdtype(ref[c].dtype, np.number): continue
    a, b, r = (t[c].astype(float) for t in (x, y, ref)); m = r.mean()
    ok = a.notna() & b.notna() & r.notna(); a, b, r = a[ok], b[ok], r[ok]
    if c.startswith("res_sum"): continue
    tot = np.mean([np.var(a - r, ddof=1), np.var(b - r, ddof=1)]); num = np.var(a - b, ddof=1)
    rows.append((c, 100*np.sqrt(tot/N)/abs(m), num/tot, 100*np.sqrt(max(tot-num, 0)/N)/abs(m)))
t = pd.DataFrame(rows, columns=["quantity", "se_pct", "numbering_share_of_variance", "se_sorted_bound_pct"])
for k in ("se_pct", "se_sorted_bound_pct"): t["2se_full_" + k[3:]] = 2 * t[k] * np.sqrt(N / full)
print(t.round(4).to_string(index=False))
for k in [c for c in t if c.startswith("2se_full")]: print(k, "below 0.1%%: %d of %d" % ((t[k] < 0.1).sum(), len(t)))
