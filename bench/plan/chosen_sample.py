#!/usr/bin/env python3
"""Arithmetic of docs/plan/chosen_sample.md: how many events can be fully simulated if 1e9 are generated, and how
precise some quantities are against a uniform sample of the same budget.

    chosen_sample.py [--compare results/generation-2026-12-08/physics/compare_pack16x16_nevt50.json]

Precision: the relative error r0 of a bin in the compare file (signed NLO weights, N0 events) becomes r0 * sqrt(N0 / N)
for a sample of N events with the same distribution. A stratum with inclusion probability p out of 1e9 generated events
gives N = 1e9 * p for its bins.
Shares of events per stratum are taken from the signed fractions of the compare file (an approximation, see the page).
"""
import argparse, json, math
ap = argparse.ArgumentParser(); ap.add_argument("--compare", default="results/generation-2026-12-08/physics/compare_pack16x16_nevt50.json")
a = ap.parse_args(); B = 3.6e10   # 10,000 node-hours in node-ms
def full(gen, sim, ngen=1e9): return min(ngen, (B - ngen * gen) / sim)
print("Costs (node-ms per event) and events")
print("| Case | Generation | Simulation and reconstruction | Uniform, all fully simulated | Generated | Fully simulated | Node-hours for generation |")
for name, g, s in (("Today (ledger, 2026-12-11)", 23.5, 97.1), ("Today, -march=znver3 with FMA accepted", 20.7, 97.1),
                   ("Assumed: generation 15, simulation 80", 15, 80), ("Assumed: generation 15, simulation 60", 15, 60)):
    print("| %s | %.1f | %.1f | %.1f M | 1,000 M | %.1f M | %.0f |" % (name, g, s, B / (g + s) / 1e6, full(g, s) / 1e6, 1e9 * g / 3.6e6))
nu0 = B / (23.5 + 97.1)
print("| Generated | Fully simulated | Fully simulated events given up | Largest gain in precision for a fully kept stratum |")
for ngen in (nu0, 5e8, 1e9):
    n = full(23.5, 97.1, ngen); print("| %.1f M | %.1f M | %.1f M | %.2f |" % (ngen / 1e6, n / 1e6, (nu0 - n) / 1e6, math.sqrt(ngen / nu0)))
for g in (20.7, 23.5 * (1 - 0.0921)):
    print("with fused multiply-add, generation %.2f: fully simulated %.1f M" % (g, full(g, 97.1) / 1e6))
d = json.load(open(a.compare)); N0 = d["events"]["new"]
def share(var, lo, hi=1e9):
    h = d[var]; e = h["bin_edges"]; return sum(f for f, x0, x1 in zip(h["fraction_new"], e, e[1:]) if x0 >= lo and x1 <= hi)
tail = {"top pT > 400 GeV": share("pt_top", 400), "jets (pT > 30 GeV, |eta| < 4.5) >= 9": share("n_jets_pt30_eta4p5", 8.5), "ttbar pT > 500 GeV": share("pt_ttbar", 500)}
mid = {"top pT 250 to 400 GeV": share("pt_top", 250, 400), "jets = 8": share("n_jets_pt30_eta4p5", 7.5, 8.5), "ttbar pT 300 to 500 GeV": share("pt_ttbar", 300, 500)}
s3, s2 = sum(tail.values()), sum(mid.values()); s1 = 1 - s3 - s2
print("shares", {k: round(v, 4) for k, v in {**tail, **mid}.items()}, "tail", round(s3, 4), "middle", round(s2, 4), "bulk", round(s1, 4))
nf = full(23.5, 97.1); nu = B / (23.5 + 97.1); p3, p2 = 1.0, 0.25
p1 = (nf - 1e9 * (s3 * p3 + s2 * p2)) / (1e9 * s1)
print("today: fully simulated %.1f M, uniform %.1f M; inclusion probabilities tail %.2f middle %.2f bulk %.4f; uniform %.4f" % (nf / 1e6, nu / 1e6, p3, p2, p1, nu / 1e9))
print("events fully simulated per stratum, design / uniform: tail %.1f M / %.1f M, middle %.1f M / %.1f M, bulk %.1f M / %.1f M"
      % (1e9 * s3 * p3 / 1e6, nu * s3 / 1e6, 1e9 * s2 * p2 / 1e6, nu * s2 / 1e6, 1e9 * s1 * p1 / 1e6, nu * s1 / 1e6))
print("| Tail share | Tail simulated | Middle simulated | Left for the bulk |")
for t3 in (s3, 0.08, 0.10):
    left = nf - 1e9 * (t3 * p3 + s2 * p2); print("| %.1f%% | %.1f M | %.1f M | %.1f M |" % (100 * t3, 1e9 * t3 / 1e6, 1e9 * s2 * p2 / 1e6, left / 1e6))
infl = (s1 / p1 + s2 / p2 + s3 / p3) * (nu / 1e9)
print("whole sample, a reco-level mean over all events: error x %.2f of the uniform sample (no use of the generator records)" % math.sqrt(infl))
print("| Quantity, relative error of one bin | Stratum | 259,268 events (measured) | Uniform, %.0f M | Chosen sample | Generator level, 1,000 M |" % (nu / 1e6))
for var, lo, hi, st, p in (("pt_top", 75, 100, "bulk", p1), ("pt_top", 300, 400, "middle", p2), ("pt_top", 400, 500, "tail", p3), ("pt_top", 500, 700, "tail", p3),
                           ("n_jets_pt30_eta4p5", 4.5, 5.5, "bulk", p1), ("n_jets_pt30_eta4p5", 7.5, 8.5, "middle", p2), ("n_jets_pt30_eta4p5", 8.5, 9.5, "tail", p3),
                           ("n_jets_pt30_eta4p5", 9.5, 10.5, "tail", p3), ("pt_ttbar", 500, 3000, "tail", p3)):
    h = d[var]; e = h["bin_edges"]; i = e.index(lo); r0 = h["fraction_error_new"][i] / h["fraction_new"][i]
    f = lambda n: 100 * r0 * math.sqrt(N0 / n)
    print("| %s [%g, %g) | %s | %.1f%% | %.3f%% | %.3f%% | %.3f%% |" % (var, lo, hi, st, 100 * r0, f(nu), f(1e9 * p), f(1e9)))
