#!/usr/bin/env python3
"""Allocation rate and where it comes from, from the dump of bench/telemetry/g5malloc.c.

  stack/run_in_image.sh python3 bench/telemetry/alloc.py malloc_<pid>.txt [...] \\
      --plugin-json bench.json --g4-source SRC --out alloc.json

Run it inside the image: the return addresses are resolved against the shared objects the
run had mapped, with `readelf` and `nm`. The event loop is cut out with the time stamps of
the benchmark plugin. Counts come from the per-thread time series (exact up to the one-second
spacing of its rows, which is interpolated); the sources come from the sampled calls, each of
which stands for G5_MALLOC_SAMPLE calls on average.

The allocation site of a sample is its innermost frame outside the allocator, the C++ runtime
and the counter itself. The phase is found with the rules of bench/telemetry/calltree.py.
"""
import argparse
import bisect
import collections
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import calltree  # noqa: E402
import perf_classify  # noqa: E402

RUNTIME = re.compile(r"libg5malloc|/libc\.so|libc-|libstdc\+\+|ld-linux|libgcc_s")


class Symbolizer:
    def __init__(self, maps):
        self.maps = sorted(maps)
        self.starts = [m[0] for m in self.maps]
        self.files = {}
        self.cache = {}

    def _load(self, path):
        segs, syms = [], []
        try:
            out = subprocess.run(["readelf", "-lW", path], capture_output=True, text=True).stdout
            for line in out.splitlines():
                p = line.split()
                if p and p[0] == "LOAD":
                    segs.append((int(p[1], 16), int(p[2], 16), int(p[4], 16)))  # offset, vaddr, filesz
            for flag in ([], ["-D"]):
                out = subprocess.run(["nm", "-C", "--defined-only", "-n"] + flag + [path],
                                     capture_output=True, text=True).stdout
                for line in out.splitlines():
                    p = line.split(" ", 2)
                    if len(p) == 3 and p[1] in "tTwWiu":
                        try:
                            syms.append((int(p[0], 16), p[2]))
                        except ValueError:
                            pass
                if syms:
                    break
        except OSError:
            pass
        syms.sort()
        return segs, [s[0] for s in syms], [s[1] for s in syms]

    def __call__(self, addr):
        v = self.cache.get(addr)
        if v is not None:
            return v
        i = bisect.bisect_right(self.starts, addr) - 1
        name, dso = "[unknown]", "[unknown]"
        if i >= 0 and addr < self.maps[i][1]:
            start, _end, off, path = self.maps[i]
            dso = path
            if path not in self.files:
                self.files[path] = self._load(path)
            segs, addrs, names = self.files[path]
            foff = addr - 1 - start + off
            va = None
            for so, sv, sz in segs:
                if so <= foff < so + sz:
                    va = foff - so + sv
                    break
            if va is not None and addrs:
                j = bisect.bisect_right(addrs, va) - 1
                if j >= 0:
                    name = calltree.strip_args(names[j])
        v = (name, os.path.basename(dso))
        self.cache[addr] = v
        return v


def parse(path):
    d = {"threads": {}, "rows": collections.defaultdict(list), "hist": collections.Counter(), "samples": [],
         "maps": [], "period": 4096}
    with open(path) as f:
        for line in f:
            k = line[:2]
            if k == "S ":
                p = line.split()
                d["samples"].append((int(p[2]), int(p[1]), int(p[3]), [int(x, 16) for x in p[4:]]))
            elif k == "R ":
                p = line.split()
                d["rows"][int(p[1])].append(tuple(int(x) for x in p[2:]))
            elif k == "H ":
                p = line.split()
                d["hist"][int(p[2])] += int(p[3])
            elif k == "T ":
                p = line.split()
                d["threads"][int(p[1])] = int(p[2])
            elif k == "P ":
                d["period"] = int(line.split()[2])
            elif k == "M ":
                p = line[2:].split(None, 5)
                if len(p) == 6 and p[5].startswith("/") and "x" in p[1]:
                    a, b = p[0].split("-")
                    d["maps"].append((int(a, 16), int(b, 16), int(p[2], 16), p[5].strip()))
    return d


def at(rows, t):
    """Cumulative (allocs, bytes, frees, reallocs) of one thread at time t (ns), interpolated."""
    if not rows:
        return (0, 0, 0, 0)
    prev = (rows[0][0], 0, 0, 0, 0) if rows[0][0] > t else None
    if prev is not None:
        return (0, 0, 0, 0)
    for r in rows:
        if r[0] >= t:
            p = prev if prev is not None else r
            if r[0] == p[0]:
                return r[1:]
            w = (t - p[0]) / (r[0] - p[0])
            return tuple(p[k] + w * (r[k] - p[k]) for k in range(1, 5))
        prev = r
    return rows[-1][1:]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dumps", nargs="+")
    ap.add_argument("--plugin-json", required=True)
    ap.add_argument("--g4-source", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.plugin_json) as f:
        pj = json.load(f)
    lo, hi = int(pj["first_begin_monotonic_s"] * 1e9), int(pj["last_end_monotonic_s"] * 1e9)
    n_events = pj["n_events"]
    # The dump of the ddsim process is the one with samples (or the largest).
    dumps = [(os.path.getsize(p), p) for p in a.dumps]
    path = max(dumps)[1]
    d = parse(path)
    cmap = perf_classify.class_map(a.g4_source)
    loop = [0.0] * 4
    startup = [0.0] * 4
    per_thread = []
    for ti, rows in d["rows"].items():
        rows.sort()
        b, e = at(rows, lo), at(rows, hi)
        for k in range(4):
            loop[k] += e[k] - b[k]
            startup[k] += b[k]
        per_thread.append({"thread": ti, "tid": d["threads"].get(ti), "allocs_in_loop": round(e[0] - b[0])})
    secs = (hi - lo) / 1e9
    period = d["period"]
    sym = Symbolizer(d["maps"])
    site = collections.Counter()
    site_bytes = collections.Counter()
    incl = collections.Counter()
    phase = collections.Counter()
    cat = collections.Counter()
    sizes = collections.Counter()
    n_s = 0
    for t, _ti, size, pcs in d["samples"]:
        if not (lo <= t <= hi):
            continue
        n_s += 1
        frames = [sym(pc) for pc in pcs]
        user = [f for f in frames if not RUNTIME.search(f[1])]
        s = user[0] if user else frames[-1] if frames else ("[none]", "")
        site[s] += 1
        site_bytes[s] += size
        cat[perf_classify.classify(s[1], s[0], cmap)] += 1
        sizes[size.bit_length()] += 1
        seen = set()
        for f in user:
            if f[0] not in seen:
                incl[f] += 1
                seen.add(f[0])
        ph = "outside the event loop frames"
        names = [f[0] for f in reversed(frames)]
        for nm in reversed(names):
            hit = None
            for rx, lab in calltree.PHASES:
                if rx.search(nm):
                    hit = lab
                    break
            if hit:
                ph = hit
                break
        phase[ph] += 1
    tot_s = max(1, n_s)

    def rows(counter, extra=None, n=40):
        out = []
        for (nm, dso), c in counter.most_common(n):
            r = {"function": nm, "dso": dso, "share_of_calls": round(c / tot_s, 5),
                 "calls_per_event_estimate": round(c * period / max(1, n_events))}
            if extra is not None:
                r["bytes_per_event_estimate"] = round(extra[(nm, dso)] * period / max(1, n_events))
            out.append(r)
        return out
    steps = None
    res = {
        "schema": "geant5-alloc/1",
        "dump": path,
        "sample_period": period,
        "events": n_events,
        "event_loop_s": round(secs, 3),
        "event_loop": {"allocs": round(loop[0]), "bytes_requested": round(loop[1]), "frees": round(loop[2]),
                       "reallocs": round(loop[3]),
                       "allocs_per_s": round(loop[0] / secs) if secs else None,
                       "bytes_per_s": round(loop[1] / secs) if secs else None,
                       "allocs_per_event": round(loop[0] / max(1, n_events)),
                       "bytes_per_event": round(loop[1] / max(1, n_events)),
                       "mean_bytes_per_alloc": round(loop[1] / loop[0], 1) if loop[0] else None},
        "before_event_loop": {"allocs": round(startup[0]), "bytes_requested": round(startup[1]),
                              "frees": round(startup[2])},
        "threads": per_thread,
        "samples_in_loop": n_s,
        "size_histogram_in_loop": [{"log2_bucket": b, "range_bytes": [0 if b == 0 else 2 ** (b - 1), 2 ** b - 1],
                                    "share": round(c / tot_s, 5)} for b, c in sorted(sizes.items())],
        "size_histogram_whole_run": [{"log2_bucket": b, "allocs": c} for b, c in sorted(d["hist"].items())],
        "by_site": rows(site, site_bytes),
        "by_function_inclusive": rows(incl, n=80),
        "by_phase": [{"phase": k, "share_of_calls": round(v / tot_s, 5)} for k, v in phase.most_common()],
        "by_site_category": [{"category": k, "share_of_calls": round(v / tot_s, 5)} for k, v in cat.most_common()],
    }
    res["steps_per_event_note"] = steps
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    el = res["event_loop"]
    print("event loop: %s allocs/s, %s per event, %s B per alloc; before loop %s allocs"
          % (el["allocs_per_s"], el["allocs_per_event"], el["mean_bytes_per_alloc"], res["before_event_loop"]["allocs"]))
    for r in res["by_site"][:15]:
        print("%6.2f%%  %s (%s)" % (100 * r["share_of_calls"], r["function"], r["dso"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
