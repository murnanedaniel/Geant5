#!/usr/bin/env python3
"""Ranked table of where the CPU goes, from the folded stacks of fold_stacks.py. Every sample is in exactly one row.

  python3 bench/telemetry/remaining.py stacks_cg.tsv.gz [--ctx stacks_ctx.tsv.gz] [--json out.json]
  python3 bench/telemetry/remaining.py stacks_cg.tsv.gz --callers REGEX      # who calls a function, and what it costs

The first rule of RULES that matches any frame of the stack decides. The cross-cut table (random numbers, libm,
allocator, ...) goes by the leaf function and overlaps with the rows: its shares must not be added to them.
"""
import argparse
import collections
import gzip
import json
import math
import re

RULES = [
    ("no event-loop frame", r"^\[cut\]"),
    ("truth handler: start and end of every track", r"ParticleHandler::(end|begin)@"),
    ("truth handler: end of event", r"ParticleHandler::"),
    ("output", r"OutputAction|EDM4hep"),
    ("hits: sensitive detectors", r"SensDet|Sensitive|ProcessHits"),
    ("user stepping actions", r"SteppingAction|G5Window|G5.*StepAction"),
    ("other user actions", r"TrackingAction|EventAction|StackingAction|RunAction|Geant4.*Action"),
    ("slab walk: cross sections and processes", r"SlabWalkManager::walk@.*;.*(GetPhysicalInteractionLength|CrossSection)"),
    ("slab walk: geometry and bookkeeping", r"SlabWalkManager::walk@"),
    ("field propagation: field value", r"PropagatorInField::.*GetFieldValue"),
    ("field propagation: navigation", r"PropagatorInField::.*Navigat"),
    ("field propagation: integration", r"PropagatorInField::"),
    ("navigation: safety for multiple scattering", r"MultipleScattering::.*(Safety|Navigat)"),
    ("navigation: safety, other", r"Safety"),
    ("navigation: ComputeStep", r"Navigator::ComputeStep|Navigation::ComputeStep"),
    ("navigation: locate and touchables", r"Navigator::|TouchableHistory|Transportation::PostStepDoIt"),
    ("transportation, other", r"Transportation::"),
    ("e-, e+: multiple scattering, step limit", r"MultipleScattering::(AlongStepGet|PostStepGet)"),
    ("e-, e+: multiple scattering, scattering", r"MultipleScattering::|UrbanMsc|WentzelVI"),
    ("charged: energy loss along the step, fluctuations", r"EnergyLossProcess::AlongStepDoIt.*Fluctuation"),
    ("charged: energy loss along the step, other", r"EnergyLossProcess::AlongStepDoIt"),
    ("charged: energy loss, step length", r"EnergyLossProcess::(AlongStepGet|PostStepGet)"),
    ("charged: delta electrons and bremsstrahlung", r"EnergyLossProcess::"),
    ("photons: interactions", r"GammaGeneralProcess::PostStepDoIt|VEmProcess::.*(Livermore|KleinNishina|BetheHeitler|Rayleigh)"),
    ("photons: step length", r"GammaGeneralProcess::"),
    ("hadronic: Bertini cascade", r"CascadeInterface::"),
    ("hadronic: other final states", r"HadronicProcess::(PostStepDoIt|AtRestDoIt)|Hadron.*DoIt|Stopping|Capture.*DoIt"),
    ("hadronic: cross sections", r"HadronicProcess::|CrossSection"),
    ("other electromagnetic processes", r"VEmProcess::|eplusAnnihilation"),
    ("decay", r"Decay"),
    ("step limiter and user cuts", r"StepLimiter|UserSpecialCuts|NeutronKiller"),
    ("track start and end", r"StartTracking|EndTracking|SetInitialStep"),
    ("stacking", r"StackManager|StackTracks|TrackStack|SubEvent"),
    ("stepping loop itself", r"SteppingManager::"),
    ("event loop and track loop", r"."),
]
RULES = [(n, re.compile(r)) for n, r in RULES]
CROSS = [(n, re.compile(r)) for n, r in [
    ("random numbers", r"MixMax|HepRandom|RandGauss|RandFlat|G4Random"),
    ("libm (log, exp, pow, ...)", r"@libm"),
    ("allocation and free", r"tbbmalloc|operator (new|delete)|(alloc|free)[^@]*@libc\.so"),
    ("libc and C++ runtime", r"@libc\.so|@libstdc"),
]]


def load(path):
    rows, head = [], ""
    with gzip.open(path, "rt") as f:
        for line in f:
            if line[0] == "#":
                head = line[2:].strip()
                continue
            n, p, s, st = line.rstrip("\n").split("\t")
            rows.append((int(n), p, s, st))
    return head, rows


_memo = {}


def row_of(st):
    if st not in _memo:
        _memo[st] = next(n for n, r in RULES if r.search(st))
    return _memo[st]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stacks")
    ap.add_argument("--ctx")
    ap.add_argument("--json")
    ap.add_argument("--callers")
    ap.add_argument("--top", type=int, default=25)
    a = ap.parse_args()
    head, rows = load(a.stacks)
    tot = sum(r[0] for r in rows)
    if a.callers:
        rx, call, incl, self_, below = re.compile(a.callers), collections.Counter(), 0, 0, collections.Counter()
        for n, _p, _s, st in rows:
            f = st.split(";")
            i = next((i for i, x in enumerate(f) if rx.search(x)), None)
            if i is None:
                continue
            incl += n
            call[" < ".join(x.split("@")[0] for x in f[max(0, i - 2):i][::-1])] += n
            below[f[i + 1] if i + 1 < len(f) else "(self)"] += n
        print("%s: inclusive %.2f%%" % (a.callers, 100 * incl / tot))
        for title, c in (("called by", call), ("time below", below)):
            for k, n in c.most_common(a.top):
                print("  %-10s %6.2f%%  %s" % (title, 100 * n / tot, k))
        return
    table, leafs, self_ = collections.Counter(), collections.Counter(), collections.Counter()
    for n, _p, _s, st in rows:
        table[row_of(st)] += n
        leaf = st.rsplit(";", 1)[-1]
        self_[leaf] += n
        for c, r in CROSS:
            if r.search(leaf):
                leafs[c] += n
                break
    out = {"samples": tot, "header": head, "rows": [], "cross_cut": [], "self": []}
    print(head)
    cum = 0
    for k, n in table.most_common():
        cum += n
        err = 100 * math.sqrt(n) / tot
        out["rows"].append({"row": k, "share": n / tot, "stat_error": err / 100})
        print("%6.2f%% +- %.2f  cum %6.2f%%  %s" % (100 * n / tot, err, 100 * cum / tot, k))
    print("sum of rows %d, samples %d" % (sum(table.values()), tot))
    print("\ncross-cut by leaf function, overlaps with the rows")
    for k, n in leafs.most_common():
        out["cross_cut"].append({"kind": k, "share": n / tot})
        print("%6.2f%%  %s" % (100 * n / tot, k))
    print("\nself time by function")
    for k, n in self_.most_common(a.top):
        out["self"].append({"function": k, "share": n / tot})
        print("%6.2f%%  %s" % (100 * n / tot, k))
    if a.ctx:
        _h, cr = load(a.ctx)
        t = sum(r[0] for r in cr)
        ps, det, cell = collections.Counter(), collections.Counter(), collections.Counter()
        for n, p, s, st in cr:
            ps[p] += n
            det[s] += n
            cell[(p, s, row_of(st))] += n
        for title, c in (("particle", ps), ("subdetector", det), ("particle, subdetector, row", cell)):
            print("\nby %s" % title)
            out["by " + title] = [{"key": k if isinstance(k, str) else list(k), "share": n / t} for k, n in c.most_common(400)]
            for k, n in c.most_common(a.top):
                print("%6.2f%%  %s" % (100 * n / t, k if isinstance(k, str) else " | ".join(k)))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
