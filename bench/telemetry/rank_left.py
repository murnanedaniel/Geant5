#!/usr/bin/env python3
"""What is left of the event loop, by piece of work, particle and volume type (docs/benchmarks/what_is_left.md).

  python3 bench/telemetry/rank_left.py stacks_ctx.tsv.gz [--cg stacks_cg.tsv.gz] [--steps plugin_steps/w*.json] [--top 30] [--leaves 5]

Input: the passes of bench/jobs/profile_stack_node.sh. Every sample is in exactly one piece of work: the first rule of WORK that matches its
stack. Samples without an event-loop frame are left out, and all shares are of the others. --cg gives the shares by
work of the pass without the step log. --steps adds the steps per event and the time per step. The last table holds the upper
bounds of the candidates (BOUNDS): all samples of the code that a change would touch.

Stacks are lost for whole threads. The line "lost against kept" compares the innermost functions of both groups.
"""
import argparse
import collections
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import costmap as cm  # noqa: E402
import remaining  # noqa: E402

WORK = [(n, re.compile(r)) for n, r in [
    ("truth record", r"ParticleHandler::"),
    ("readout window and output", r"G5Readout|OutputAction|EDM4hep"),
    ("hits", r"SensDet|Sensitive|ProcessHits"),
    ("user actions", r"SteppingAction|G5Window|G5.*StepAction|TrackingAction|EventAction|StackingAction|RunAction|Geant4[A-Z][A-Za-z]*Action"),
    ("slab walk: cross sections", r"SlabWalkManager::walk@.*;.*(GetPhysicalInteractionLength|CrossSection)"),
    ("slab walk: geometry and bookkeeping", r"SlabWalkManager::walk@"),
    ("multiple scattering: safety and relocation", r"MultipleScattering::.*(Safety|Navigat)"),
    ("multiple scattering: step limit", r"MultipleScattering::(AlongStepGet|PostStepGet)"),
    ("multiple scattering: scattering", r"MultipleScattering::|UrbanMsc|WentzelVI"),
    ("ionisation and bremsstrahlung: step length", r"EnergyLossProcess::(AlongStepGet|PostStepGet)"),
    ("ionisation and bremsstrahlung: fluctuations", r"EnergyLossProcess::AlongStepDoIt.*Fluctuation"),
    ("ionisation and bremsstrahlung: mean loss", r"EnergyLossProcess::AlongStepDoIt"),
    ("ionisation and bremsstrahlung: secondaries", r"EnergyLossProcess::"),
    ("photon: interactions", r"GammaGeneralProcess::PostStepDoIt|VEmProcess::.*(Livermore|KleinNishina|BetheHeitler|Rayleigh)"),
    ("photon: step length", r"GammaGeneralProcess::"),
    ("hadronic: elastic", r"HadronElasticProcess::PostStepDoIt"),
    ("hadronic: neutron capture", r"NeutronCapture[^;]*::PostStepDoIt|NeutronRadCapture|HadronCapture"),
    ("hadronic: Bertini cascade", r"CascadeInterface::"),
    ("hadronic: other final states", r"HadronicProcess::(PostStepDoIt|AtRestDoIt)|Hadron.*DoIt|Stopping|Capture.*DoIt"),
    ("hadronic: step length and cross sections", r"HadronicProcess::|CrossSection"),
    ("other electromagnetic processes", r"VEmProcess::|eplusAnnihilation"),
    ("decay", r"Decay"),
    ("transport in field: field value", r"PropagatorInField::.*GetFieldValue"),
    ("transport in field: geometry", r"PropagatorInField::.*(Navigat|Safety|DistanceTo)"),
    ("transport in field: integration and propagator", r"PropagatorInField::"),
    ("transport: relocation and touchables", r"Transportation::PostStepDoIt|Navigator::Locate|TouchableHistory|SetGeometricallyLimited"),
    ("transport: distance to the boundary", r"Transportation::AlongStepGet.*(Navigat|DistanceTo)"),
    ("transport: safety at the end point", r"Transportation::.*Safety"),
    ("transport: the process itself", r"Transportation::"),
    ("step limiter and user cuts", r"StepLimiter|UserSpecialCuts|NeutronKiller"),
    ("start and end of tracks, stacking", r"StartTracking|EndTracking|SetInitialStep|StackManager|StackTracks|TrackStack|SubEvent|G4Track::|TrackingManager::"),
    ("step loop", r"SteppingManager::|ElectronManager::|SlabWalkManager::"),
    ("event loop", r"."),
]]
ZERO, FIELD = ("ECal", "HCal", "muon system"), ("tracker", "world and solenoid")
NEUTRAL = ("photon", "neutron")
BOUNDS = [  # name, particles, volume types, rule for the stack or the piece of work
    ("constant field: driver with stepper and field value, field region", None, FIELD, r"IntegrationDriver|GetFieldValue"),
    ("  of it the field value", None, FIELD, r"PropagatorInField::.*GetFieldValue"),
    ("zero field: own code of propagator, locator, track copies", None, ZERO, r"(PropagatorInField|IntersectionLocator|MultiLevelLocator|G4FieldTrack)::[^;]*$"),
    ("voxel search: distance to the boundary, neutral, tracker and world", NEUTRAL, FIELD, "work=transport: distance to the boundary"),
    ("  of it G4VoxelNavigation::ComputeStep itself", NEUTRAL, FIELD, r"VoxelNavigation::ComputeStep[^;]*$"),
    ("angle and fluctuation sampling: own code", None, None, r"(UrbanMscModel::(SampleCosineTheta|ComputeTheta0)|UrbanFluctuation::)[^;]*$"),
]
INTERACTION = re.compile(r"interactions|final states|Bertini|elastic|capture|hits")
TYPES = [("tracker", r"Pixels|Strips|PST|BeamPipe"), ("ECal", r"ECal"), ("HCal", r"HCal"), ("muon system", r"Muon")]


def volume_type(s):
    return next((n for n, r in TYPES if re.search(r, s)), "no track" if s in ("no track", "-") else "world and solenoid")


def particle(p):
    return {"e-": "e-/e+", "e+": "e-/e+", "gamma": "photon", "neutron": "neutron"}.get(p, "no track" if p in ("no track", "-") else "other")


_memo = {}


def work(st):
    if st not in _memo:
        _memo[st] = next(n for n, r in WORK if r.search(st))
    return _memo[st]


def lost_against_kept(rows):
    c = {True: collections.Counter(), False: collections.Counter()}
    for n, _p, _s, st in rows:
        c[st.startswith("[cut]")][st.rsplit(";", 1)[-1]] += n
    a, b = c[True], c[False]
    x, y = sum(a.values()), sum(b.values())
    if x and y:
        d = {k: 100 * (a[k] / x - b[k] / y) for k in set(a) | set(b)}
        k = max(d, key=lambda q: abs(d[q]))
        print("  lost against kept: half the summed difference %.1f points, largest %+.2f (%s)" % (sum(map(abs, d.values())) / 2, d[k], k))


def good(path):
    head, rows = remaining.load(path)
    all_ = sum(r[0] for r in rows)
    lost_against_kept(rows)
    rows = [r for r in rows if not r[3].startswith("[cut]")]
    n = sum(r[0] for r in rows)
    print("%s: %d samples, %.2f%% without an event-loop frame" % (os.path.basename(path), all_, 100 * (all_ - n) / all_))
    return rows, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ctx")
    ap.add_argument("--cg")
    ap.add_argument("--steps", nargs="+")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--leaves", type=int, default=5)
    a = ap.parse_args()
    rows, T = good(a.ctx)
    W, P, V, PV, WV, WP, cell, leaf = (collections.Counter() for _ in range(8))
    for n, p, s, st in rows:
        w, p, v = work(st), particle(p), volume_type(s)
        W[w] += n; P[p] += n; V[v] += n; PV[p, v] += n; WV[w, v] += n; WP[w, p] += n; cell[w, p, v] += n
        leaf[w, st.rsplit(";", 1)[-1].split("@")[0]] += n
    cg = None
    if a.cg:
        r2, n2 = good(a.cg)
        cg = collections.Counter()
        for n, _p, _s, st in r2:
            cg[work(st)] += n
    vs, ps = [k for k, _ in V.most_common()], [k for k, _ in P.most_common()]
    print("\nwork, %% of the event loop%s; then by volume type; then by particle" % (" (pass with the step log | pass without)" if cg else ""))
    print("%-50s %6s %6s   " % ("", "log", "no log") + " ".join("%9s" % v[:9] for v in vs) + " | " + " ".join("%8s" % p for p in ps))
    for w, n in W.most_common():
        print("%-50s %6.2f %6s   " % (w, 100 * n / T, "%.2f" % (100 * cg[w] / n2) if cg else "") + " ".join("%9.2f" % (100 * WV[w, v] / T) for v in vs)
              + " | " + " ".join("%8.2f" % (100 * WP[w, p] / T) for p in ps))
    print("%-50s %6.2f %6s   " % ("all", 100, "") + " ".join("%9.2f" % (100 * V[v] / T) for v in vs) + " | " + " ".join("%8.2f" % (100 * P[p] / T) for p in ps))
    print("\nlargest cells: work, particle, volume type")
    for k, n in cell.most_common(a.top):
        print("%6.2f +- %.2f  %s" % (100 * n / T, 100 * math.sqrt(n) / T, " | ".join(k)))
    print("\nlargest functions in each piece of work, % of the event loop")
    for w, n in W.most_common():
        l = collections.Counter({k[1]: c for k, c in leaf.items() if k[0] == w})
        print("%-50s %s" % (w, ", ".join("%s %.2f" % (k[-48:], 100 * c / T) for k, c in l.most_common(a.leaves))))
    if a.steps:
        S, K, move, ev = collections.Counter(), collections.Counter(), collections.Counter(), 0
        for path in a.steps:
            d = json.load(open(path))
            ev += d["n_events"]
            for r, q, pr, _e, n, t, _l, _d in d["step_cells"]:
                p, v = particle(cm.particle_group(d["particles"][q])), volume_type(cm.subdetector(d["regions"][r]))
                S[p, v] += n; K[p, v] += t
                move[p, v] += n * (d["processes"][pr] == "Transportation")
        tot, tt = sum(S.values()), sum(K.values())
        inside = sum(n for (p, _v), n in PV.items() if p != "no track")
        print("\n%d events, %.3f million steps per event. cost: the share of the event loop divided by the share of steps, 1 = average step" % (ev, tot / ev / 1e6))
        print("%-10s %-20s %10s %8s %8s %8s %6s" % ("particle", "volume type", "k steps/ev", "% steps", "% timer", "% loop", "cost"))
        for (p, v), n in S.most_common():
            if n / tot > 0.001:
                print("%-10s %-20s %10.1f %8.2f %8.2f %8.2f %6.2f" % (p, v, n / ev / 1e3, 100 * n / tot, 100 * K[p, v] / tt, 100 * PV[p, v] / T, (PV[p, v] / inside) / (n / tot)))
    print("\nupper bounds, % of the event loop")
    for name, ps_, vs_, rule in BOUNDS:
        hit = (lambda st: work(st) == rule[5:]) if rule.startswith("work=") else re.compile(rule).search
        n = sum(r[0] for r in rows if (ps_ is None or particle(r[1]) in ps_) and (vs_ is None or volume_type(r[2]) in vs_) and hit(r[3]))
        print("%-70s %6.2f" % (name, 100 * n / T))
    if a.steps:
        # a walk can replace the steps that end at a boundary; their cost is taken as that of the mean step without its interaction
        for v in ("HCal", "muon system"):
            x = sum(sum(n for (w, q, u), n in cell.items() if (q, u) == (p, v) and not INTERACTION.search(w)) * move[p, v] / S[p, v] for p in NEUTRAL)
            print("%-70s %6.2f" % ("walk: boundary steps of photons and neutrons, " + v, 100 * x / T))


if __name__ == "__main__":
    main()
