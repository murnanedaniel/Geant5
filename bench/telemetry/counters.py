#!/usr/bin/env python3
"""Hardware counters of the golden unit: whole-run totals and shares by perf category.

  # totals over the event loop, from `perf stat -x , -I 1000 -o stat.csv`
  python3 bench/telemetry/counters.py stat stat.csv --start START --plugin-json bench.json --out c.json

  # counts by category, from `perf record -e ev1,ev2 -F 499` (no call graph)
  perf script -i perf.data --symfs SYMFS --ns -F time,event,period,ip,sym,dso \\
      | python3 bench/telemetry/counters.py sampled --plugin-json bench.json --g4-source SRC --out c.json

`stat`: perf stat prints one line per event and interval, with the time since perf started.
START is the CLOCK_MONOTONIC time at which perf was started (written by the job script just
before), so an interval maps to monotonic time and the event loop is cut out with the time
stamps of the benchmark plugin. Intervals are one second; the first and the last interval of
the loop are counted in proportion to their overlap with it.

`sampled`: each sample carries the period of its event, so the sum of periods per function
estimates the count of that event in the function. Functions are filed under the categories
of bench/perf_classify.py. Without precise sampling the hardware attributes an event a few
instructions late (skid); at the level of functions and categories this is small, inside a
function it is not.
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def window(plugin_json, many=False):
    """Event-loop window in monotonic seconds. With several plugin files, the window in which
    all workers were inside their event loops."""
    files = plugin_json if isinstance(plugin_json, list) else [plugin_json]
    lo, hi = [], []
    for p in files:
        with open(p) as f:
            d = json.load(f)
        lo.append(d["first_begin_monotonic_s"])
        hi.append(d["last_end_monotonic_s"])
    return (max(lo), min(hi)) if many else (min(lo), max(hi))


def parse_stat(path):
    """{event: [(t_end_s, count), ...]} from perf stat -x , -I output."""
    out = collections.defaultdict(list)
    if not os.path.exists(path) and os.path.exists(path + ".gz"):
        path += ".gz"
    import gzip
    with (gzip.open(path, "rt") if path.endswith(".gz") else open(path)) as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split(",")
            if len(parts) < 4:
                continue
            try:
                t = float(parts[0])
            except ValueError:
                continue
            val, ev = parts[1], parts[3]
            try:
                c = float(val)
            except ValueError:
                continue  # <not counted> or <not supported>
            out[ev].append((t, c))
    return out


def stat_totals(path, start, lo, hi):
    series = parse_stat(path)
    res = {}
    for ev, rows in series.items():
        tot = 0.0
        prev = 0.0
        for t_end, c in rows:
            a, b = start + prev, start + t_end
            prev = t_end
            if b <= a:
                continue
            ov = max(0.0, min(b, hi) - max(a, lo))
            tot += c * ov / (b - a)
        res[ev] = tot
    return res


def cmd_stat(a):
    if a.plugin_dir:
        files = [os.path.join(a.plugin_dir, f) for f in sorted(os.listdir(a.plugin_dir)) if f.endswith(".json")]
        lo, hi = window(files, many=True)
    else:
        lo, hi = window(a.plugin_json)
    with open(a.start) as f:
        start = float(f.read().strip())
    tot = stat_totals(a.stat, start, lo, hi)
    res = {"schema": "geant5-counters/1", "source": a.stat, "window_monotonic_s": [lo, hi],
           "window_s": round(hi - lo, 3), "counts": {k: round(v) for k, v in tot.items()}}
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    for k, v in sorted(tot.items()):
        print("%-60s %.4g" % (k, v))


def cmd_sampled(a):
    import perf_classify
    cmap = perf_classify.class_map(a.g4_source)
    lo, hi = window(a.plugin_json)
    rx = re.compile(r"^\s*(\d+)\.(\d+):\s+(\d+)\s+(\S+):\s+[0-9a-f]+\s+(.*)\s+\((.*)\)\s*$")
    by_cat = collections.defaultdict(collections.Counter)
    by_sym = collections.defaultdict(collections.Counter)
    sym_cat = {}
    n = 0
    for line in sys.stdin:
        m = rx.match(line)
        if not m:
            continue
        t = int(m.group(1)) + int(m.group(2).ljust(9, "0")[:9]) * 1e-9
        if not (lo <= t <= hi):
            continue
        n += 1
        period, ev, sym, dso = int(m.group(3)), m.group(4), m.group(5), m.group(6)
        k = (sym, dso)
        cat = sym_cat.get(k)
        if cat is None:
            cat = sym_cat[k] = perf_classify.classify(dso, sym, cmap)
        by_cat[cat][ev] += period
        by_sym[(sym.split("(")[0], os.path.basename(dso), cat)][ev] += period
    events = sorted({e for c in by_cat.values() for e in c})
    res = {"schema": "geant5-counters-sampled/1", "samples": n, "events": events,
           "window_monotonic_s": [lo, hi],
           "by_category": [{"category": c, "counts": dict(v)} for c, v in
                           sorted(by_cat.items(), key=lambda kv: -sum(kv[1].values()))],
           "by_function": [{"function": k[0], "dso": k[1], "category": k[2], "counts": dict(v)} for k, v in
                           sorted(by_sym.items(), key=lambda kv: -kv[1].get(events[0], 0))[:300]] if events else []}
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    print("samples %d, events %s" % (n, events))
    for r in res["by_category"][:12]:
        print(r["category"], r["counts"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("stat")
    p.add_argument("stat")
    p.add_argument("--start", required=True, help="file with the monotonic time at which perf started")
    p.add_argument("--plugin-json", help="bench.json of a single-process run")
    p.add_argument("--plugin-dir", help="directory of bench.json files of a multi-process run")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_stat)
    p = sub.add_parser("sampled")
    p.add_argument("--plugin-json", required=True)
    p.add_argument("--g4-source", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_sampled)
    a = ap.parse_args()
    if not a.cmd:
        ap.error("stat or sampled")
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
