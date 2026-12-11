#!/usr/bin/env python3
"""Stop when a pool of the window jobs did not run with the options of its arm.

  python3 bench/gate/window_arms.py arm <log lines of the pool> --exact yes|no --window yes|no --rule none|visit|hit [--constant yes] [--workers 16]
  python3 bench/gate/window_arms.py combination <result dir> --events N --rule visit|hit

The first form reads the marker lines that the workers printed (same_options.py) and compares them with what the arm asks for.
The second form is the verdict of bench/jobs/finish_combination_node.sh: the options of the four pools, all three comparisons over
all events, and equal counts of kept tracks and added steps with and without the exact options.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from same_options import options  # noqa: E402

POOLS = {"limit_stock": (False, False), "limit_exact": (True, False), "rule_stock": (False, True), "rule_exact": (True, True)}


def check_arm(path, exact, window, rule, workers=16, constant=False):
    """What is wrong with the options of one pool, as a list. rule is None, visit or hit. constant: the constant field in the solenoid."""
    o = options(path)
    want = {"workers": workers, "time_limit": "25.5" if window else "off", "readout_window": "25" if window else None,
            "slab_walk gamma": exact, "slab_walk neutron": exact, "electron_manager e-": "lean" if exact else None,
            "electron_manager e+": "lean" if exact else None, "zero_field": "on" if exact else None,
            "constant_field": "on" if constant else None, "null_field": []}
    bad = ["%s is %s and should be %s" % (k, o.get(k), v) for k, v in want.items() if o.get(k) != v]
    rules = re.findall(r"G5_WINDOW_FINISH rule=(\d+) ", open(path).read())
    expect = [] if rule is None else [{"visit": "1", "hit": "2"}[rule]] * workers
    if rules != expect:
        bad.append("the finish rule is %s in %d workers" % (sorted(set(rules)) or "off", len(rules)))
    return bad


def counts(path):
    found = re.findall(r"G5_WINDOW_FINISH rule=\d+ tracks=(\d+) steps=(\d+)", open(path).read())
    return tuple(sum(int(f[i]) for f in found) for i in (0, 1))


def check_combination(res, events, rule):
    bad = []
    for pool, (exact, with_rule) in POOLS.items():
        bad += ["%s: %s" % (pool, b) for b in check_arm("%s/logs_%s.txt" % (res, pool), exact, True, rule if with_rule else None)]
    for x, y, same in (("limit_stock", "limit_exact", True), ("rule_stock", "rule_exact", True), ("limit_exact", "rule_exact", False)):
        name = "%s and %s" % (x, y)
        try:
            d = json.load(open("%s/bitwise_%s_%s.json" % (res, x, y)))
        except (OSError, ValueError) as e:
            bad.append("%s: no comparison (%s)" % (name, e))
            continue
        if d["events_compared"] != events or d["events_only_in_reference"] or d["events_only_in_candidate"]:
            bad.append("%s: %s of %d events compared" % (name, d["events_compared"], events))
        if (d["identical"] is True and d["events_differing"] == 0) != same:
            bad.append("%s: %s events differ" % (name, d["events_differing"]))
    a, b = counts(res + "/logs_rule_stock.txt"), counts(res + "/logs_rule_exact.txt")
    if a != b or a[0] == 0:
        bad.append("kept tracks and added steps: %s and %s" % (a, b))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd")
    sub.required = True   # as an argument only from Python 3.7
    p = sub.add_parser("arm")
    p.add_argument("log")
    p.add_argument("--exact", required=True, choices=["yes", "no"])
    p.add_argument("--window", required=True, choices=["yes", "no"])
    p.add_argument("--rule", required=True, choices=["none", "visit", "hit"])
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--constant", default="no", choices=["yes", "no"])
    p = sub.add_parser("combination")
    p.add_argument("res")
    p.add_argument("--events", type=int, required=True)
    p.add_argument("--rule", required=True, choices=["visit", "hit"])
    a = ap.parse_args()
    if a.cmd == "arm":
        bad = check_arm(a.log, a.exact == "yes", a.window == "yes", None if a.rule == "none" else a.rule, a.workers, a.constant == "yes")
        print("ARM " + ("as asked" if not bad else "WRONG: " + "; ".join(bad)))
    else:
        bad = check_combination(a.res, a.events, a.rule)
        print("COMBINATION " + ("PASSES" if not bad else "FAILS: " + "; ".join(bad)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
