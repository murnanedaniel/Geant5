#!/usr/bin/env python3
"""The saving S of each inner-loops arm from the paired replay runs (docs/benchmarks/bertini_inner_loops.md, measurement 5).

  inner_ab.py timing.csv [--times DIR] [--w 7.96] [--boot 1000] [--json OUT]

timing.csv has one row per pair: arm, pair, which build ran first, order, and the timed thread CPU of A1 and of the arm. With C the mean
over pairs, S = W x (1 - C_arm / C_A1) node-ms per event, and its standard error comes from the paired differences d = C_A1 - C_arm:
SE = W x sd(d) / sqrt(n) / C_A1. The interval is S +- 2 SE (rule 3 of the page).

With --times, the per-call times of every run (DIR/<arm>_<pair>_<build>.csv[.xz]) give the error from the choice of the calls: the calls
are drawn again with replacement, and S is recomputed from the per-call sums over all runs of each build.
"""
import argparse, csv, glob, json, lzma, math, os, random


def per_call(path):
    op = lzma.open if path.endswith(".xz") else open
    with op(path, "rt") as f:
        r = csv.reader(f)
        next(r)
        return {int(i): int(t) for i, t in r}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("timing")
    ap.add_argument("--times")
    ap.add_argument("--w", type=float, default=7.96)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.timing)))
    out = {}
    for arm in sorted({r["arm"] for r in rows}, key=lambda x: (len(x), x)):
        rs = [r for r in rows if r["arm"] == arm]
        ca = [float(r["cpu_ns_A1"]) for r in rs]
        cb = [float(r["cpu_ns_arm"]) for r in rs]
        n = len(rs)
        d = [x - y for x, y in zip(ca, cb)]
        ma, mb, md = sum(ca) / n, sum(cb) / n, sum(d) / n
        sd = math.sqrt(sum((x - md) ** 2 for x in d) / (n - 1)) if n > 1 else float("nan")
        S = a.w * (1 - mb / ma)
        se = a.w * sd / math.sqrt(n) / ma
        first_arm = [x for x, r in zip(d, rs) if r["first"] == arm]
        first_a1 = [x for x, r in zip(d, rs) if r["first"] == "A1"]
        o = {"pairs": n, "C_A1_s": ma / 1e9, "C_arm_s": mb / 1e9, "S": S, "se_pairs": se, "lo": S - 2 * se, "hi": S + 2 * se,
             "S_arm_first": a.w * (sum(first_arm) / len(first_arm)) / ma if first_arm else None,
             "S_A1_first": a.w * (sum(first_a1) / len(first_a1)) / ma if first_a1 else None}
        if a.times:
            ta, tb = {}, {}
            for r in rs:
                for b, acc in (("A1", ta), (arm, tb)):
                    f = glob.glob(os.path.join(a.times, "%s_%s_%s.csv*" % (arm, r["pair"], b)))
                    if len(f) != 1:
                        raise SystemExit("times of %s pair %s build %s: %d files" % (arm, r["pair"], b, len(f)))
                    for i, t in per_call(f[0]).items():
                        acc[i] = acc.get(i, 0) + t
            keys = sorted(ta)
            if sorted(tb) != keys:
                raise SystemExit("%s: the runs of A1 and the arm cover different calls" % arm)
            rng = random.Random(7)
            boots = []
            for _ in range(a.boot):
                pick = [keys[rng.randrange(len(keys))] for _ in keys]
                sa, sb = sum(ta[k] for k in pick), sum(tb[k] for k in pick)
                boots.append(a.w * (1 - sb / sa))
            mu = sum(boots) / len(boots)
            o["se_calls"] = math.sqrt(sum((x - mu) ** 2 for x in boots) / (len(boots) - 1))
            o["S_from_calls"] = a.w * (1 - sum(tb.values()) / sum(ta.values()))
        out[arm] = o
        line = "%-3s pairs=%d C_A1=%.3f s C_arm=%.3f s  S=%.3f +- %.3f (pairs) node-ms/event  interval [%.3f, %.3f]" % (
            arm, n, ma / 1e9, mb / 1e9, S, se, S - 2 * se, S + 2 * se)
        if "se_calls" in o:
            line += "  se(calls)=%.3f" % o["se_calls"]
        line += "  S(arm first)=%.3f S(A1 first)=%.3f" % (o["S_arm_first"] or float("nan"), o["S_A1_first"] or float("nan"))
        print(line)
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
