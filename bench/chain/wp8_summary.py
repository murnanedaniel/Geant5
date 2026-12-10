#!/usr/bin/env python3
"""Old against new, stage by stage, from the result files of one wp8_chain_role.sh job: wp8_summary.py <result dir>"""
import json
import os
import sys

d = sys.argv[1]
tot, bad = {}, set()
print("%-12s %5s %6s %8s %9s %9s %9s %7s %8s" % ("stage", "units", "ok", "events", "outer", "in proc", "cpu", "busy", "RSS GiB"))
for arm in ("old", "new", "r01"):
    for s in ("digi", "pandora", "tables", "package"):
        f = os.path.join(d, "%s_%s.json" % (arm, s))
        if not os.path.exists(f):
            print("%-12s missing" % (arm + " " + s))
            bad.add(arm)
            continue
        r = json.load(open(f))
        if r["units_ok"] != r["units"]:
            bad.add(arm)
            print("%-12s %5d %6d FAILED UNITS" % (arm + " " + s, r["units"], r["units_ok"]))
            if not r["units_ok"]:
                continue
        ev = r["events_total"]
        if s == "package" and r["units_ok"] == r["units"]:     # the last chunk of a release is shorter than 1,000 events
            ev = {17: 16384, 66: 65536}.get(r["units"], ev)
        w = 1000.0 * r["wall_s_first_start_to_last_exit"] / ev
        k = r["events_total"] / float(ev)
        tot.setdefault(arm, [0, 0])
        tot[arm][0] += w
        tot[arm][1] += r["cpu_node_ms_per_event"] * k
        print("%-12s %5d %6d %8d %9.2f %9.2f %9.2f %6.0f%% %8.1f" % (
            arm + " " + s, r["units"], r["units_ok"], ev, w, r["node_ms_per_event_in_process"] * k,
            r["cpu_node_ms_per_event"] * k, 100 * r["node_busy_fraction_of_128_cores"], r["peak_rss_gib_per_unit_max"]))
for arm, (w, c) in tot.items():
    print("%s total: %.2f node-ms per event outer, %.2f of CPU (all cores busy)%s" % (arm, w, c, "; INCOMPLETE: stages or units missing" if arm in bad else ""))
