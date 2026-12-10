import collections, re, sys
c = {"chord": collections.Counter(), "accurate": collections.Counter()}; r = collections.Counter(); d = collections.Counter(); ns = collections.Counter(); done = 0; steps = 0
for l in open(sys.argv[1]):
    done += "G5_DDSIM_DONE rc=0" in l
    kv = dict(re.findall(r"(\w+)=(\S+)", l))
    if l.startswith("G5_ZEROFIELD_CALLS"):
        k = kv.pop("kind"); c[k].update({a: int(b) for a, b in kv.items()}); c[k]["threads"] += 1
    elif l.startswith("G5_ZEROFIELD_DIFFER"): _, n, v = l.split(); d[n] += int(v)
    elif l.startswith("G5_ZEROFIELD_REPLAY"):
        w = {"chord": int(kv["chord"]), "accurate": int(kv["accurate"])}
        for a in ("records", "chord", "accurate", "differ_stock", "differ_short", "differ_straight_line"): r[a] += int(kv[a])
        for k in w:
            for m in ("copy", "stock", "short"): ns[k, m] += w[k] * float(kv["ns_%s_%s" % (k, m)])
print("workers done", done)
for k in c: print(k, dict(c[k]))
print("differing values", dict(d)); print("replay", dict(r))
tot = collections.Counter()
for k in ("chord", "accurate"):
    v = {m: ns[k, m] / max(1, r[k]) for m in ("copy", "stock", "short")}
    out = c[k]["outside"]
    for m in v: tot[m] += v[m] * out
    print(k, "ns per call:", {m: round(x, 1) for m, x in v.items()}, "ratio %.4f" % ((v["short"] - v["copy"]) / (v["stock"] - v["copy"])))
print("calls weighted: ratio %.4f, thread-seconds stock %.1f short %.1f in the run" % ((tot["short"] - tot["copy"]) / (tot["stock"] - tot["copy"]), (tot["stock"] - tot["copy"]) * 1e-9, (tot["short"] - tot["copy"]) * 1e-9))
