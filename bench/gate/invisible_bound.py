#!/usr/bin/env python3
"""Oracle bound of invisible subtrees (docs/benchmarks/invisible_subtrees.md) from bench/jobs/invisible_census_node.sh.

    invisible_bound.py <result dir> [--json out.json]

Shares are of the summed time of all tracks. The bound in node-ms is that share of the official figure (--reference, node-ms per
event of the whole Geant4 stage), which is larger than the event loop: an upper bound. The pools of this job are short, so their own
node-ms are dominated by the start.
"""
import argparse
import glob
import json
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result")
    ap.add_argument("--json")
    ap.add_argument("--reference", type=float, default=83.6, help="official node-ms per event (docs/hill_climb.md)")
    a = ap.parse_args()
    files = sorted(glob.glob(f"{a.result}/census/invisible_*.json"))
    events = tracks = ns = 0.0
    every = defaultdict(lambda: [0.0, 0.0, 0.0])
    inv = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    factors = None
    for f in files:
        d = json.load(open(f))
        events += d["events"]; tracks += d["tracks"]; ns += d["ns"]; factors = d["factors"]
        for p, w, n, st, t in d["all"]:
            x = every[(p, w)]; x[0] += n; x[1] += st; x[2] += t
        for p, w, e, r, roots, n, st, t in d["invisible"]:
            x = inv[(p, w, e, r)]; x[0] += roots; x[1] += n; x[2] += st; x[3] += t
    off = json.load(open(f"{a.result}/pool_official.json"))["pool"]
    cen = json.load(open(f"{a.result}/pool_census.json"))["pool"]
    node_ms = 3.6e6 / off["events_per_node_hour_outer"]
    loop_ms = a.reference
    total_inv = sum(x[3] for x in inv.values())
    by = lambda key: {k: sum(x[3] for kk, x in inv.items() if key(kk) == k) / ns for k in sorted({key(kk) for kk in inv}, key=lambda k: (str(type(k)), k))}
    r = {"files": len(files), "events": events, "tracks_per_event": tracks / events, "track_time_s_per_event": ns / events / 1e9,
         "node_ms_official": node_ms, "node_ms_census": 3.6e6 / cen["events_per_node_hour_outer"], "reference_node_ms": loop_ms,
         "cpu_s_loop_official": off["cpu_s_per_event_loop"], "cpu_s_loop_census": cen["cpu_s_per_event_loop"],
         "invisible_share": total_inv / ns, "bound_node_ms": total_inv / ns * loop_ms,
         "invisible_roots_per_event": sum(x[0] for x in inv.values()) / events,
         "invisible_tracks_per_event": sum(x[1] for x in inv.values()) / events,
         "share_by_root_particle": by(lambda k: k[0]), "share_by_root_place": by(lambda k: k[1]),
         "share_by_particle_and_place": {f"{p} {w}": v for (p, w), v in by(lambda k: (k[0], k[1])).items()},
         "share_by_root_energy_bin": by(lambda k: k[2]),
         "rule_factors": factors, "share_by_rule": by(lambda k: k[3]), "rule_node_ms": {k: v * loop_ms for k, v in by(lambda k: k[3]).items()},
         "own_time_share": {f"{p} {w}": x[2] / ns for (p, w), x in sorted(every.items()) if x[2] > 0}}
    print(f"{len(files)} files, {events:.0f} events, {r['tracks_per_event']:.0f} tracks and {r['track_time_s_per_event']:.2f} thread seconds of tracks per event")
    print(f"short pools: official {node_ms:.2f} node-ms, with the census {r['node_ms_census']:.2f}; CPU of the event loop "
          f"{r['cpu_s_loop_official']:.3f} and {r['cpu_s_loop_census']:.3f} s per event; reference {loop_ms:.1f} node-ms")
    print(f"invisible subtrees: {r['invisible_share']:.2%} of the track time, bound {r['bound_node_ms']:.2f} node-ms; "
          f"{r['invisible_roots_per_event']:.0f} roots and {r['invisible_tracks_per_event']:.0f} tracks per event")
    for name in ("share_by_root_particle", "share_by_root_place", "share_by_particle_and_place", "share_by_rule"):
        print(name + ": " + ", ".join(f"{k} {v:.2%}" for k, v in r[name].items()))
    print("share_by_root_energy_bin (2 per decade from 10 keV): " + ", ".join(f"{k} {v:.2%}" for k, v in r["share_by_root_energy_bin"].items()))
    print("own time of all tracks: " + ", ".join(f"{k} {v:.1%}" for k, v in r["own_time_share"].items() if v >= 0.005))
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
