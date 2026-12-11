"""Signed cross-section per Born multiplicity of all independent runs: combine_signs.py <signs_per_run.jsonl>"""
import collections, json, math, sys
R = [json.loads(l) for l in open(sys.argv[1])]
bad = [r for r in R if "error" in r or r["rc"] or sum(r["n"].values()) != r["requested"]]
print(len(R), "runs, left out", len(bad))
by = {}
packs = collections.defaultdict(set)
for r in R:
    if r in bad: continue
    k = (r["seed"], r["requested"], json.dumps(r["n"], sort_keys=True)); s = (r["seed"], r["requested"])
    packs[s].add(r["job"] + "/" + r["pack"]); by.setdefault(s, []).append(r)
diff = [s for s, v in by.items() if len({json.dumps(x["n"], sort_keys=True) for x in v}) > 1]
print(len(by), "different seeds; same seed with other counts:", len(diff), [sorted(packs[s]) for s in diff[:3]])
T = collections.Counter(); P = collections.defaultdict(collections.Counter)
for s, v in by.items():
    T.update(v[0]["n"]); P[v[0]["job"]].update(v[0]["n"])
def show(n, T):
    N = sum(T.values()); W = 10466.75 / N
    print("%-12s %8d events " % (n, N) + "  ".join("%d: %.1f +- %.1f" % (k, (T["%d+" % k] - T["%d-" % k]) * W, W * math.sqrt(T["%d+" % k] + T["%d-" % k])) for k in (0, 1, 2)), " all %.1f +- %.1f, negative %.3f%%" % (W * sum(v if k[-1] == "+" else -v for k, v in T.items()), W * math.sqrt(N), 100 * sum(v for k, v in T.items() if k[-1] == "-") / N), "abs 2 partons %.1f" % ((T["2+"] + T["2-"]) * W))
for j, t in sorted(P.items()): show(j, t)
show("all", T)
