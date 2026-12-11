"""Per-run quantities of two arms, paired by seed, the two excluded seeds left out: merged cross-section, survival and signed survival. <runs dir> <ref arm> <test arm> <checks dir>"""
import glob, gzip, json, math, statistics as st, sys
R, a, b, C = sys.argv[1:]
def get(arm):
    x, s, n = {}, {}, {}
    for f in glob.glob(R + "/" + arm + "_n?/run_*/run.json"):
        r = json.load(open(f))
        if r["rc"] or r["seed"] in (91000015, 92000012): continue
        p = f.split("/")
        w = [l[0] == "-" for l in gzip.open("%s/%s/obs_%s.txt.gz" % (C, p[-3], p[-2][4:]), "rt") if l[0] != "#" and l.strip()]
        k = r["seed"]; x[k] = r["fxfx_xs_pb_as_printed"][0]; s[k] = r["events_out"] / r["events_requested"]; n[k] = (len(w) - 2 * sum(w)) / r["events_requested"]
    return x, s, n
out = []
for name, u, v in zip(("cross_section_per_run", "merging_survival_per_run", "signed_survival"), get(a), get(b)):
    assert set(u) == set(v)
    u, v = [u[q] for q in sorted(u)], [v[q] for q in sorted(v)]
    m, k = st.mean(u), st.mean(v)
    d, e = k / m - 1, st.stdev([y / m - k / m * x / m for x, y in zip(u, v)]) / math.sqrt(len(u))
    out.append("%s:%.6f:%.6f" % (name, d, e)); print("%-16s %.5g -> %.5g  %+.2f%% +- %.2f%% (%.1f se) pairs %d" % (name, m, k, 100 * d, 100 * e, d / e, len(u)), file=sys.stderr)
print(" ".join(out))
