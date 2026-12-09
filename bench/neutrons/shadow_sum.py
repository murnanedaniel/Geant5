#!/usr/bin/env python3
"""Sum the G5_SHADOW lines of G5RetardedShadowAction over worker logs and print the table.

  shadow_sum.py <log.txt> [<log.txt> ...] [--json out.json]

Columns c0..c8: tracker hits with no window, t - r/c < 25, 50, 100, 150 ns; calorimeter contributions accepted
by DDCaloDigi's time rule (count, energy MeV); calorimeter contributions, all (count, energy MeV).
"""
import argparse, json, re
ap = argparse.ArgumentParser(); ap.add_argument("logs", nargs="+"); ap.add_argument("--json"); a = ap.parse_args()
tot = {}; rules = {}; nlog = 0
kv = lambda line: dict(re.findall(r"(\w+)=([^\s]+)", line))
for f in a.logs:
    seen = False
    for line in open(f, errors="replace"):
        if line.startswith("G5_SHADOW_TOTAL"):
            seen = True
            for k, v in kv(line).items(): tot[k] = tot.get(k, 0.0) + float(v)
        elif line.startswith("G5_SHADOW "):
            d = kv(line); r = d.pop("rule"); rr = rules.setdefault(r, {})
            for k, v in d.items(): rr[k] = rr.get(k, 0.0) + float(v)
    nlog += seen
cols = ["trk all", "trk<25", "trk<50", "trk<100", "trk<150", "calo acc n", "calo acc E", "calo all n", "calo all E"]
print(f"{nlog} logs, {tot['steps']:.4g} steps; neutrons {100 * tot['neutron_ticks'] / tot['ticks']:.1f}% of step CPU")
print("totals: " + "  ".join(f"{c}={tot['c%d' % i]:.6g}" for i, c in enumerate(cols)))
print(f"{'rule':6s}{'CPU %':>8s}{'n CPU %':>9s}" + "".join(f"{c:>12s}" for c in cols) + "   (lost, % of total)")
out = {"logs": nlog, "totals": tot, "rules": {}}
for r, d in rules.items():
    cpu = 100 * d["lost_ticks"] / tot["ticks"]; ncpu = 100 * d["lost_neutron_ticks"] / tot["ticks"]
    lost = [100 * d["c%d" % i] / tot["c%d" % i] if tot["c%d" % i] else 0 for i in range(9)]
    out["rules"][r] = {"cpu_pct": cpu, "neutron_cpu_pct": ncpu, "lost_pct": dict(zip(cols, lost)),
                       "lost_abs": {c: d["c%d" % i] for i, c in enumerate(cols)}, "lost_tracks": d["lost_tracks"]}
    print(f"{r:6s}{cpu:8.2f}{ncpu:9.2f}" + "".join(f"{x:12.4f}" for x in lost))
if a.json: json.dump(out, open(a.json, "w"), indent=1)
