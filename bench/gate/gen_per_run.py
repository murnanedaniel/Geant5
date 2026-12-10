#!/usr/bin/env python3
"""The two per-run quantities of a generator sample, as --extra arguments for physics_gate.py --mode generation.

    gen_per_run.py <pack dir> [<pack dir> ...] [--ref-xs M:SE] [--ref-survival M:SE]

MadGraph prints the FxFx cross-section of a run with a normalisation that goes as one over the number of requested
events (weights with event_norm = sum, divided by the events read). Runs of different sizes are therefore brought to
17,500 requested events, the size of the Release 1 runs, before they are averaged. Sizes are combined with the
inverse variance. The defaults are the 199 runs of the Release 1 production (docs/benchmarks/generation_packed.md).
"""
import argparse, glob, json, math, sys
ap = argparse.ArgumentParser(); ap.add_argument("packs", nargs="+")
ap.add_argument("--ref-xs", default="0.08883:0.00022"); ap.add_argument("--ref-survival", default="0.46302:0.00025")
ap.add_argument("--combine", choices=("inverse-variance", "events"), default="inverse-variance",
                help="weight of each pack in the mean: its inverse variance, or its requested events. State the choice before the run.")
a = ap.parse_args()
def ms(v):
    m = sum(v) / len(v); return m, math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1) / len(v))
xs, sv, ev, n, k, seen = [], [], [], 0, 0, set()
for p in a.packs:
    r = [json.load(open(f)) for f in sorted(glob.glob(p + "/run_*/run.json"))]
    r = [x for x in r if x["rc"] == 0 and x["events_out"]]
    if len({x["events_requested"] for x in r}) != 1: sys.exit("%s: runs of different sizes in one pack" % p)
    if len(r) < 8: sys.exit("%s: %d runs are too few for a standard error" % (p, len(r)))
    new = {(x["seed"], x["events_requested"], x["t_start"]) for x in r}
    if len(new) != len(r) or new & seen: sys.exit("%s: a run is given twice" % p)
    seen |= new
    ev.append(sum(x["events_requested"] for x in r))
    n += sum(x["events_out"] for x in r); k += len(r)
    xs.append(ms([x["fxfx_xs_pb_as_printed"][0] * x["events_requested"] / 17500.0 for x in r]))
    sv.append(ms([x["events_out"] / x["events_requested"] for x in r]))
    print(p.rstrip("/").split("/")[-1], "runs %d xs %.5f +- %.5f survival %.5f +- %.5f" % ((len(r),) + xs[-1] + sv[-1]), file=sys.stderr)
out = []
for name, g, ref in (("cross_section_per_run", xs, a.ref_xs), ("merging_survival_per_run", sv, a.ref_survival)):
    r, e = map(float, ref.split(":")); w = [1 / s ** 2 for _, s in g] if a.combine == "inverse-variance" else ev
    m = sum(x * y for (x, _), y in zip(g, w)) / sum(w); s = math.sqrt(sum((y * q) ** 2 for (_, q), y in zip(g, w))) / sum(w)
    out.append("--extra %s:%.5f:%.5f" % (name, m / r - 1, m / r * math.hypot(s / m, e / r)))
print("--expect-test-events %d --expect-test-runs %d %s" % (n, k, " ".join(out)))
