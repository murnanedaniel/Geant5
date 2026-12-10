#!/usr/bin/env python3
"""Refuse to compare two runs when an option other than the tested one differs.

  python3 bench/gate/same_options.py <log lines of run 1> <log lines of run 2> --tested electron_manager

Each input holds the lines with G5_ markers of all workers of a run (logs_*.txt of the job scripts). The options are read from
what the workers printed, not from what the job asked for. Every worker of a run must have printed the same: the job scripts keep the
directory of the worker in front of each line (w3/log.txt:G5_...), and without it only the totals can be checked. Exits with 0 only if
the tested option differs and all others are equal: the time limit, the volumes with a null field, the particles with the slab
walk, the mode of the electron manager, the zero-field and constant-field code, the readout window, and the events and threads per worker. An option that prints none of these lines is not seen
here; the job scripts therefore also compare the option strings of two runs that they start themselves.
"""
import argparse
import json
import re
import sys


def options(path):
    """Options of a run, from the marker lines of its workers."""
    lines = [re.match(r"(?:(\S+/log\.txt):)?(.*)", l).groups() for l in open(path).read().splitlines()]
    text = [l for _, l in lines]
    printed = {}
    for worker, l in lines:
        m = re.match(r"G5_(WINDOW|DDSIM_DONE|SLAB_WALK \w+ tracks|ELECTRON_MANAGER \S+ mode|ZERO_FIELD mode|CONSTANT_FIELD mode|READOUT window_ns|NULLFIELD \S+ \S+)", l)
        if m:
            printed.setdefault(worker, []).append(m[0].replace("G5_WINDOW", "time limit"))
    if None in printed and len(printed) > 1:
        sys.exit("%s: some lines have no worker" % path)
    if len({tuple(sorted(v)) for v in printed.values()}) > 1:
        sys.exit("%s: the workers did not print the same lines" % path)
    done = [re.search(r"rc=(\S+) .*events=(\d+) threads=(\d+)", l) for l in text if l.startswith("G5_DDSIM_DONE")]
    n = len(done)
    if None not in printed and len(printed) != n:
        sys.exit("%s: lines of %d workers, %d finished" % (path, len(printed), n))
    if not n or None in done or any(m[1] != "0" for m in done):
        sys.exit("%s: no finished worker, or one that failed" % path)

    def each(name, values, per_worker=1):
        """The one value that all n workers printed, None if none printed any."""
        if not values:
            return None
        if len(set(values)) != 1 or len(values) != n * per_worker:
            sys.exit("%s: the workers differ in %s: %d lines of %d workers, values %s" % (path, name, len(values), n, sorted(set(values))[:4]))
        return values[0]

    o = {"workers": n, "events, threads": each("events", [(m[2], m[3]) for m in done])}
    window = [l for l in text if l.startswith("G5_WINDOW ")]
    o["time_limit"] = each("time_limit", [re.search(r"limit_ns=(\S+)", l)[1] if "limit_ns=" in l else l.split()[1] for l in window])
    if o["time_limit"] is None:
        sys.exit("%s: no line about the time limit" % path)
    for kind in ("gamma", "neutron"):
        walk = [re.search(r"planes_crossed=(\d+)", l)[1] != "0" for l in text if l.startswith("G5_SLAB_WALK %s tracks=" % kind)]
        o["slab_walk " + kind] = bool(each("slab_walk " + kind, walk))
    hcal = [l for l in text if l.startswith("G5_HCAL_WALK ")]
    if any(not re.search(r"_planes=[1-9]", l) for l in hcal):
        sys.exit("%s: the walk crossed no plane in the HCal" % path)
    o["hcal_walk"] = each("hcal_walk", [re.search(r"mode=(\w+)", l)[1] for l in hcal])
    for kind in ("e-", "e+"):
        o["electron_manager " + kind] = each("electron_manager", [re.search(r"mode=(\w+)", l)[1] for l in text if l.startswith("G5_ELECTRON_MANAGER %s mode=" % kind)])
    zero = [l for l in text if l.startswith("G5_ZERO_FIELD mode=")]
    if any(not re.search(r" shortened=[1-9]\d* differ=0$", l.strip()) for l in zero):
        sys.exit("%s: the zero-field code was never used, or its check found a difference" % path)
    o["zero_field"] = each("zero_field", [re.search(r"mode=(\w+)", l)[1] for l in zero])
    const = [l for l in text if l.startswith("G5_CONSTANT_FIELD mode=")]
    if any(not re.search(r" shortened=[1-9]\d* differ=0$", l.strip()) for l in const):
        sys.exit("%s: the constant-field code was never used, or its check found a difference" % path)
    o["constant_field"] = each("constant_field", [re.search(r"mode=(\w+)", l)[1] for l in const])
    readout = [re.match(r"G5_READOUT window_ns=(\S+) events=(\d+) ", l) for l in text if l.startswith("G5_READOUT ")]
    if None in readout or any(m[2] == "0" for m in readout):
        sys.exit("%s: the readout window saw no event" % path)
    o["readout_window"] = each("readout_window", [m[1] for m in readout])
    null = {}
    for l in text:
        if l.startswith("G5_NULLFIELD"):
            key = " ".join(l.split()[1:3])
            null[key] = null.get(key, 0) + 1
    if any(c % n for c in null.values()):
        sys.exit("%s: the workers differ in the null field" % path)
    o["null_field"] = sorted(null)
    return o


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--tested", required=True, nargs="+", choices=["time_limit", "slab_walk", "electron_manager", "zero_field", "constant_field", "hcal_walk", "readout_window", "null_field", "nothing"],
                    help="several: all of them have to differ; nothing: two runs of the same configuration")
    o = ap.parse_args()
    a, b = options(o.a), options(o.b)
    differ = sorted(k for k in a if a[k] != b[k])
    other = [k for k in differ if k.split()[0] not in o.tested]
    print(json.dumps({"run 1": a, "run 2": b, "differ": differ}))
    if other:
        sys.exit("REFUSED: the runs also differ in " + ", ".join("%s (%s, %s)" % (k, a[k], b[k]) for k in other))
    if o.tested == ["nothing"]:
        print("OPTIONS: all equal")
        return
    same = [t for t in o.tested if t not in {k.split()[0] for k in differ}]
    if same:
        sys.exit("REFUSED: the tested option %s is the same in both runs" % ", ".join(same))
    for k, name in (("zero_field", "zero-field"), ("constant_field", "constant-field")):
        if k in o.tested and {a[k], b[k]} != {None, "on"}:
            sys.exit("REFUSED: the %s code has to be off in one run and on in the other, not in check mode" % name)
    if "electron_manager" in o.tested and len([k for k in differ if k.startswith("electron_manager")]) != 2:
        sys.exit("REFUSED: the electron manager differs for one of e- and e+ only")
    print("OPTIONS: only %s differs" % ", ".join(differ))


if __name__ == "__main__":
    main()
