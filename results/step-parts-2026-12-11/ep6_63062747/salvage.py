# Step cost of mode direct from what job 63062747 kept: the cycles line of perf stat was dropped by the parser (fixed after),
# so cycles come from instructions / IPC (two decimals), and CPU time from G5_DDSIM_DONE user_s.
#   python3 salvage.py <dir with perf.csv and logs.txt>
import re, statistics as st, sys
d = sys.argv[1]
P, L = {}, {}
for l in open(d + "/perf.csv"):
    f = l.strip().split(","); P[f[0]] = (float(f[1]), float(f[1]) / float(f[6]))
for l in open(d + "/logs.txt"):
    t = l.split(".log:")[0]; x = L.setdefault(t, {})
    m = re.search(r"direct_steps=(\d+)", l)
    if m: x["n"] = int(m.group(1))
    m = re.search(r"G5_DDSIM_DONE rc=0 wall_s=([\d.]+) user_s=([\d.]+)", l)
    if m: x["user"] = float(m.group(2))
def ms(x): return st.mean(x), 2 * st.stdev(x) / len(x) ** .5
di, dc, du, n, lu, li, lc = [], [], [], [], [], [], []
for p in range(64):
    a, b = "lean_%d" % p, "direct_%d" % p
    N = L[b]["n"]; n.append(N)
    di.append((P[a][0] - P[b][0]) / N); dc.append((P[a][1] - P[b][1]) / N); du.append(L[a]["user"] - L[b]["user"])
    lu.append(L[a]["user"]); li.append(P[a][0]); lc.append(P[a][1])
st_ = [k for k in L if k.startswith("start_")]
su = st.mean(L[k]["user"] for k in st_); si = st.mean(P[k][0] for k in st_); sc = st.mean(P[k][1] for k in st_)
print("pairs %d, eligible e- steps per event %.0f" % (len(n), st.mean(n) / 4))
print("saved per eligible step: instructions %.1f +- %.1f, cycles %.1f +- %.1f (2 SE)" % (*ms(di), *ms(dc)))
for name, f in (("instructions", [x * N / (c - si) for x, N, c in zip(di, n, li)]), ("cycles", [x * N / (c - sc) for x, N, c in zip(dc, n, lc)]),
                ("cpu time", [x / (u - su) for x, u in zip(du, lu)])):
    m, e = ms(f); print("%s: saved share of the event loop %.3f%% +- %.3f%%, at 83.6 node-ms %.3f +- %.3f node-ms" % (name, 100 * m, 100 * e, 83.6 * m, 83.6 * e))
