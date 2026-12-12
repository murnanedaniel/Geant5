#!/usr/bin/env python3
"""Step paths of e-/e+ and decision margins from the G5_EM_CENSUS lines of all workers (mode census of the electron manager).
  em_census.py census.txt.gz"""
import collections, gzip, sys
SUB = {1: "CoulombScat", 2: "eIoni", 3: "eBrem", 5: "annihil", 10: "msc", 91: "Transportation", 401: "StepLimiter", 402: "UserCuts", 4095: "none"}
STAT = ["World", "Geom", "AtRest", "Along", "Post", "User", "Forced", "Undef"]
REG = ["other", "ECal", "HCal", "?"]
paths, ties, single, unknown = collections.Counter(), {}, 0, 0
tick = collections.Counter()
for l in gzip.open(sys.argv[1], "rt"):
    if not l.startswith("G5_EM_CENSUS"): continue
    w = l.split()
    if w[1] == "path":
        d = dict(x.split("=") for x in w[2:])
        k = ("e+" if d["kind"] == "1" else "e-", REG[int(d["region"])], STAT[int(d["status"])], SUB.get(int(d["defined_by"]), d["defined_by"]), d["asked"],
             "boundary" if d["boundary"] == "1" else "", "sec" if d["secondaries"] == "1" else "", "alive" if d["alive"] == "1" else "end",
             "first" if d["first"] == "1" else "", ">100MeV" if d["high"] == "1" else "")
        paths[k] += int(d["steps"]); tick[k] += int(d["ticks"])
    elif w[1] == "tie":
        v = list(map(int, w[3:])); ties[w[2]] = [a + b for a, b in zip(ties.get(w[2], [0] * len(v)), v)]
    elif w[1] == "lookups":
        continue   # repeated lookups: bench/telemetry/lookup_ceiling.py
    else:
        d = dict(x.split("=") for x in w[1:]); single += int(d["single_proposal"]); unknown += int(d["geometry_not_known"])
for sel, name in ((lambda k: True, "all e+-"), (lambda k: k[1] in ("ECal", "HCal"), "e+- in the calorimeters")):
    T = sum(t for k, t in tick.items() if sel(k)); N = sum(n for k, n in paths.items() if sel(k))
    top = sorted((k for k in tick if sel(k)), key=lambda k: -tick[k])
    print("\n%s: %d steps, %d paths, mean %.0f ticks per step" % (name, N, len(top), T / N))
    c = 0
    for i, k in enumerate(top[:15]):
        c += tick[k]
        print("%2d %5.1f%% ticks (cum %5.1f%%) %5.1f%% steps %6.0f ticks/step  %s" % (i + 1, 100. * tick[k] / T, 100. * c / T, 100. * paths[k] / N, tick[k] / paths[k], " ".join(x for x in k if x)))
    for n in (10, 20, 50, 100):
        print("top %d paths by ticks: %.1f%% of ticks; by steps: %.1f%% of steps" % (n, 100. * sum(tick[k] for k in top[:n]) / T,
              100. * sum(sorted((paths[k] for k in top), reverse=True)[:n]) / N))
print("\nmargins (relative; bins: fraction of the log-energy bin width in units of ln E)")
for t, v in ties.items():
    s = sum(v)
    cum = lambda e: sum(v[b] for b in range(len(v)) if b == 0 or b - 18 < e) / s   # share below 1e(e)
    print("%-12s n=%d exact=%.2e  <1e-12 %.2e  <1e-9 %.2e  <1e-6 %.2e  <1e-5 %.2e  <1e-4 %.2e  <1e-3 %.2e  <1e-2 %.3f" % (t, s, v[0] / s, cum(-12), cum(-9), cum(-6), cum(-5), cum(-4), cum(-3), cum(-2)))
print("single proposal (no competition) %d, geometry margin not known (navigator called, not limited) %d" % (single, unknown))
