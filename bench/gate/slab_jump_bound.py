#!/usr/bin/env python3
"""Bound of a jump through the ECal slabs (docs/benchmarks/slab_jump.md) from the logs of bench/jobs/slab_jump_node.sh.

    slab_jump_bound.py <result dir> [--threads-per-node 256] [--json out.json]

The time of a call is its time-stamp counter ticks minus the mean of an empty pair of reads, for the calls timed in one walk of eight.
Per process: the calls that a cache predicts (bit for bit, see the exact pool) cost their mean time; replacing them costs the mean time
of the prediction. The bound is the difference, in thread seconds per event, divided by the threads of a node: node-ms per event.
"""
import argparse
import json
import re
import sys


def parse(path):
    """Sums of the G5_SLAB_JUMP lines of all workers: {kind: {"walk": {...}, "proc": {name: {...}}}}."""
    out = {}
    for line in open(path):
        m = re.search(r"G5_SLAB_JUMP (gamma|neutron) (.*)", line)
        if not m:
            continue
        kind, rest = m.groups()
        fields = dict(kv.split("=", 1) for kv in rest.split())
        k = out.setdefault(kind, {"walk": {}, "proc": {}, "hz": []})
        if "proc" in fields:
            name = fields.pop("proc")
            d = k["proc"].setdefault(name, {"type": fields.pop("type")})
            fields.pop("type", None)
        else:
            fields.pop("mode")
            k["hz"].append(float(fields.pop("tsc_hz")))
            d = k["walk"]
        for key, v in fields.items():
            d[key] = d.get(key, 0) + float(v)
    return out


def bound(res, threads):
    official = json.load(open(f"{res}/pool_official.json"))["pool"]
    timing = json.load(open(f"{res}/pool_time.json"))["pool"]
    events = timing["total_events"]
    t, x = parse(f"{res}/logs_time.txt"), parse(f"{res}/logs_exact.txt")
    rows, total = [], {"calls_s": 0.0, "walk_s": 0.0, "walk_cost_s": 0.0, "track_s": 0.0, "track_cost_s": 0.0}
    exact = True
    for kind in ("gamma", "neutron"):
        if kind not in t:
            continue
        w = t[kind]["walk"]
        hz = sum(t[kind]["hz"]) / len(t[kind]["hz"])
        empty = w["empty_ticks"] / w["empty_pairs"]
        for name, p in t[kind]["proc"].items():
            q = x[kind]["proc"][name]
            for key in ("calls", "first_in_material", "draws", "predicted", "by_track"):
                if p[key] != q[key]:
                    sys.exit(f"{kind} {name}: {key} differs between the time and the exact pool")
            ok = q["same"] == q["predicted"] and q["by_track_same"] == q["by_track"] and q["engine_moved"] == 0 and p["differ"] == 0
            exact &= ok
            call = p["call_ticks"] / p["timed"] - empty
            walk_call = p["predicted_call_ticks"] / p["timed_predicted"] - empty if p["timed_predicted"] else 0.0
            track_call = p["by_track_call_ticks"] / p["timed_by_track"] - empty if p["timed_by_track"] else 0.0
            predict = max(p["predict_ticks"] / p["timed"] - empty, 0.0)
            per = lambda n, ticks: n * ticks / hz / events          # thread seconds per event
            r = {"kind": kind, "process": name, "type": p["type"], "calls_per_event": p["calls"] / events,
                 "share_walk_cache": p["predicted"] / p["calls"], "share_track_cache": p["by_track"] / p["calls"],
                 "share_draw": p["draws"] / p["calls"], "ticks_call": call, "ticks_predicted_call": walk_call,
                 "ticks_track_call": track_call, "ticks_predict": predict, "empty_ticks": empty, "exact": ok,
                 "drew_unpredicted": q["drew_unpredicted"],
                 "calls_s": per(p["calls"], call), "walk_s": per(p["predicted"], walk_call), "walk_cost_s": per(p["predicted"], predict),
                 "track_s": per(p["by_track"], track_call), "track_cost_s": per(p["by_track"], predict)}
            rows.append(r)
            for key in total:
                total[key] += r[key]
    to_ms = 1000.0 / threads
    loop = timing["cpu_s_per_event_loop"]
    result = {
        "events": events, "threads_per_node": threads, "exact": exact,
        "node_ms_official": 3.6e6 / official["events_per_node_hour_outer"], "node_ms_time": 3.6e6 / timing["events_per_node_hour_outer"],
        "cpu_s_per_event_loop": loop,
        "calls_node_ms": total["calls_s"] * to_ms, "calls_share_of_loop": total["calls_s"] / loop,
        "bound_walk_cache_node_ms": (total["walk_s"] - total["walk_cost_s"]) * to_ms,
        "bound_with_track_cache_node_ms": (total["walk_s"] - total["walk_cost_s"] + total["track_s"] - total["track_cost_s"]) * to_ms,
        "rows": rows}
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("result")
    ap.add_argument("--threads-per-node", type=int, default=256)
    ap.add_argument("--json")
    a = ap.parse_args()
    r = bound(a.result, a.threads_per_node)
    print(f"{r['events']} events; official {r['node_ms_official']:.2f} node-ms, with the timing {r['node_ms_time']:.2f}")
    print(f"{'particle':8} {'process':17} {'calls/ev':>10} {'walk':>6} {'track':>6} {'draw':>6} {'call':>6} {'pred.':>6} {'track':>6} {'model':>6} exact")
    for x in r["rows"]:
        print(f"{x['kind']:8} {x['process']:17} {x['calls_per_event']:10.0f} {x['share_walk_cache']:6.1%} {x['share_track_cache']:6.1%} "
              f"{x['share_draw']:6.1%} {x['ticks_call']:6.1f} {x['ticks_predicted_call']:6.1f} {x['ticks_track_call']:6.1f} {x['ticks_predict']:6.1f} {x['exact']}")
    print(f"calls in walks: {r['calls_node_ms']:.2f} node-ms per event, {r['calls_share_of_loop']:.2%} of the event loop")
    print(f"bound, cache per walk: {r['bound_walk_cache_node_ms']:.2f} node-ms; with the cache per track: {r['bound_with_track_cache_node_ms']:.2f}")
    print(f"all predictions bit for bit: {r['exact']}")
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
