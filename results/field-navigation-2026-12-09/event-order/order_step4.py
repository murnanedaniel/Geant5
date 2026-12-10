"""Measured gain of sorting: standard errors of null field - stock on batch 2 (7,680 events), without and with sorting."""
import json, math, sys
u, s = ({q["quantity"]: q for q in json.load(open(f))["quantities"]} for f in sys.argv[1:3])
k = math.sqrt(7680 / 102400); T = 0.001; n = [0, 0]; flips = []
def se(q): return q["std_err"]
print("%-28s %10s %10s %7s" % ("quantity", "2se unsort", "2se sorted", "ratio"))
for c in u:
    a, b = 2 * k * se(u[c]), 2 * k * se(s[c]); th = T
    if not (a and b): continue
    if u[c]["kind"] == "mean":
        n[0] += a < th; n[1] += b < th
        if (a < th) != (b < th): flips.append(c)
    if abs(b / a - 1) > 0.03: print("%-28s %10.3g %10.3g %7.2f  %s" % (c, a, b, b / a, u[c]["kind"]))
print("kinds:", sorted({q["kind"] for q in u.values()}))
print("means with 2 se below 0.1%% at 102,400 events: %d unsorted, %d sorted; changed: %s" % (*n, flips))
