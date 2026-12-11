#!/usr/bin/env python3
"""Was the option under test active in every run of a gate? Run it before physics_gate.py.

  options_active.py --g4 <candidate g4 dir> --ref-g4 <stock g4 dir> --runs 1000 1002 ... --walk both --limit 25.5
                    [--ref-summaries DIR --test-summaries DIR] [--events 64] [--json out.json]
  options_active.py --from-records <limit> <events per run> drop|none <run list> <batch dir>...     the check again on what a gate job kept. drop, none:
                    whether the runs had to drop electrons. run list: a file with the run ids; each needs exactly one record, and no other run may have one

A candidate whose option never reached Geant4 is stock, and the gate passes it. For every run this tool asks for:
  walk      the log of the run has the counters of each particle of --walk, with walks and planes above zero;
  limit     in the raw Geant4 output of the run, the tracker and muon hits of the first --events events with a retarded
            time t - |x|/c past the limit plus 0.5 ns are less than a thousandth of the share in the stock file of the
            same run. They need not be zero: the limit acts between steps, and a slow particle can end a step late
            (run 1028 of the null-field gate: 1 hit of 363,943 at 26.9 ns, 34,089 in stock). The limit is
            read from the output because the line G5_WINDOW is printed when the action is deleted, which does not
            happen in a run with several threads;
            With --official the rule --late-finish hit lets a late track complete its tracker and muon hits, so some late hits are intended.
            The condition is then: the log has the limit in as many stepping actions as there are threads, and the late hits are not more than
            the tracks that finish a hit (G5_WINDOW_FINISH, whole run) times --events / --run-events, their expected number in these
            events. This takes at most one late hit per such track. A few late hits from another cause would stay below this limit and aren't seen;
  field     with --null-field PREFIXES: for every prefix the log has the same number of "set" lines from each thread
            (a positive multiple of --threads) and no volume was skipped. With --uniform-field: one line per thread.
            The lines are printed when a worker sets the field at the start of the run; they do not name the thread;
  dropped   with --dropped-below MEV: the log has this limit and a count of dropped electrons above zero;
            With --drop-settings TEXT (born_*, deep_* and factor of --em-settings): the line G5_EM_DROP has the limits of this text,
            every thread dropped electrons and all have the same scattering models. With TEXT none: no line of the log has a drop;
  official  with --official: late tracks finish their hits (rule 2 of G5_WINDOW_FINISH), the lean e-/e+ step and the zero-field driver
            worked in every thread, with no difference;
  differs   with the summaries: the Geant4-level quantities of the run are not all equal to those of stock
            (tracker_simhits, tracker_simhit_de, particles, calo_energy, paired by generator event).
Exit code 0 only if every run meets every condition.
"""
import argparse
import glob
import gzip
import json
import os
import re
import sys
from collections import Counter

C = 299.792458  # mm / ns
QUANTITIES = ["tracker_simhits", "tracker_simhit_de", "particles", "calo_energy"]


def late_hits(path, events, limit):
    import awkward as ak
    import numpy as np
    import uproot
    tree = uproot.open(path)["events"]
    total, late, latest = 0, 0, 0.0
    for name in tree.keys(recursive=False):
        if "%s/%s.pathLength" % (name, name) not in tree or "%s/%s.time" % (name, name) not in tree:
            continue
        a = [ak.to_numpy(ak.flatten(tree["%s/%s.%s" % (name, name, v)].array(entry_stop=events)))
             for v in ("time", "position.x", "position.y", "position.z")]
        if not len(a[0]):
            continue
        t = a[0] - np.sqrt(a[1].astype(float) ** 2 + a[2].astype(float) ** 2 + a[3].astype(float) ** 2) / C
        total += len(t)
        late += int((t > limit).sum())
        latest = max(latest, float(t.max()))
    return total, late, latest


def null_field_lines(log, prefixes, threads):
    """Number of "set" lines per prefix, and whether every thread set every prefix and skipped nothing."""
    names = re.findall(r"G5_NULLFIELD set (\S+)", log)
    found = {p: sum(n.startswith(p) for n in names) for p in (x.strip() for x in prefixes.split(",")) if p}
    good = bool(found) and all(n > 0 and n % threads == 0 for n in found.values())
    return found, good and not re.search(r"G5_NULLFIELD (skip|no )", log)


def dropped_electrons(log, below, threads=None):
    """Electrons dropped at creation, 0 if the log does not show this limit in both places (docs/benchmarks/em_settings.md).
    With threads: also 0 unless every one of them dropped some and all have the same scattering models."""
    asked = re.findall(r"^G5_EM_SETTINGS apply_cuts=.* electron_floor_MeV=(\S+),when made$", log, re.M)
    count = re.findall(r"^G5_EM_SETTINGS stopped_when_made=(\d+)$", log, re.M)
    ends = re.findall(r"^G5_EM_THREAD_END id=(\S+) dropped=(\d+)$", log, re.M)
    each = [int(x) for _, x in ends]
    models = re.findall(r"^G5_EM_THREAD id=\S+ (plates=\S+ .*)$", log, re.M)
    if threads and (len(each) != threads or len({i for i, _ in ends}) != threads or min(each) == 0 or len(models) != threads or len(set(models)) != 1 or sum(each) != sum(map(int, count))):
        return 0
    return int(count[0]) if len(asked) == len(count) == 1 and float(asked[0]) == below else 0


def drop_per_calorimeter(log, text, threads=None):
    """The same for limits per calorimeter. text "none": -1 if the log shows no drop, else 0."""
    line = re.findall(r"^G5_EM_DROP (any_MeV=\S+ deep_MeV=\S+ factor=\S+) on=(\d)$", log, re.M)
    count = re.findall(r"^G5_EM_SETTINGS stopped_when_made=(\d+)$", log, re.M)
    if text == "none":
        return -1 if all(on == "0" for _, on in line) and all(int(n) == 0 for n in count) else 0
    want = {"born": [0.0] * 4, "deep": [0.0] * 4, "factor": 1.0}
    for k, v in (x.split("=") for x in text.split(",")):
        if k == "factor":
            want[k] = float(v)
        else:
            want[k[:4]][["_eb", "_ee", "_hb", "_he"].index(k[4:])] = float(v)
    numbers = lambda v: ",".join("%g" % x for x in v)
    if line != [("any_MeV=%s deep_MeV=%s factor=%g" % (numbers(want["born"]), numbers(want["deep"]), want["factor"]), "1")] or len(count) != 1:
        return 0
    return dropped_electrons(log, 0.0, threads)


def official_options(log, threads):
    """Late tracks finish their hits, lean e-/e+ step, zero-field driver: the lines written at the end of the run."""
    finish = re.findall(r"^G5_WINDOW_FINISH rule=(\d) tracks=(\d+)", log, re.M)
    zero = re.findall(r"^G5_ZERO_FIELD mode=(\S+) threads=(\d+) calls=(\d+) outside=\d+ shortened=(\d+) differ=(\d+)", log, re.M)
    lean = re.findall(r"^G5_ELECTRON_MANAGER (e[-+]) mode=(\S+) tracks=(\d+) .*left_out=(\d+)", log, re.M)
    return (len(finish) == 1 and finish[0][0] == "2" and int(finish[0][1]) > 0
            and len(zero) == 1 and zero[0][0] == "on" and int(zero[0][1]) == threads and int(zero[0][3]) > 0 and zero[0][4] == "0"
            and [x[:2] for x in lean] == [("e-", "lean"), ("e+", "lean")] and all(int(x[2]) > 0 and int(x[3]) > 0 for x in lean))


def late_hits_finish(log, limit, threads, late, events, run_events):
    """With --late-finish hit: (good, expected number of finishing tracks in these events, stepping actions with the limit)."""
    window = re.findall(r"^G5_WINDOW limit_ns=(\S+) actions=(\d+) stopped=(\d+) born_late=(\d+)", log, re.M)
    finish = re.findall(r"^G5_WINDOW_FINISH rule=2 tracks=(\d+)", log, re.M)
    if len(window) != 1 or len(finish) != 1:
        return False, 0.0, 0
    expected, actions = int(finish[0]) * events / run_events, int(window[0][1])
    return float(window[0][0]) == limit and actions == threads and int(window[0][2]) > 0 and int(window[0][3]) > 0 and late <= expected, expected, actions


def one_record_each(found, expected):
    """What is wrong if every expected run should have exactly one record, as a list."""
    count = Counter(found)
    return (["no run is expected"] if not expected else []) + ["run %d has %d records" % (r, count[r]) for r in sorted(set(count) | set(expected)) if count[r] != 1 or r not in expected]


def from_records(dirs, limit, run_events, drop, run_ids, events=64):
    """The condition on late hits again, from the records of batches that a gate job kept: options_active_*.json, and the log and run.json of
    every run. The other conditions are taken from the same record, one by one."""
    good, n, found = True, 0, []
    for d in dirs:
        rows = [r for f in sorted(glob.glob(os.path.join(d, "options_active_*.json"))) for r in json.load(open(f))]
        if not rows:
            print("BAD %s: no record" % d)
            good = False
        for row in rows:
            found.append(row["run"])
            p = os.path.join(d, "runs", str(row["run"]))
            log = gzip.open(os.path.join(p, "ddsim.log.gz"), "rt", errors="replace").read()
            threads = json.load(open(os.path.join(p, "run.json")))["threads"]
            late, expected, actions = late_hits_finish(log, limit, threads, row["test_late_hits"], events, run_events)
            rest = {"walk": row["walks_gamma"] > 0 and row["walks_neutron"] > 0, "official": official_options(log, threads), "dropped": row["electrons_dropped"] > 0 if drop else row["electrons_dropped"] == -1,
                    "hits": row["test_hits"] > 0 and row["stock_late_hits"] > 0,
                    "differs": row.get("events_differing") is not None and min(row["events_differing"].values()) > 0 and row["paired_events"] == run_events}
            ok = late and all(rest.values())
            good, n = good and ok, n + 1
            print("%s run %d late_hits=%d expected_finishing_tracks=%.1f stock=%d actions=%d of %d threads, first check %s, now %s%s" % (
                d, row["run"], row["test_late_hits"], expected, row["stock_late_hits"], actions, threads, row["ok"], ok, "" if all(rest.values()) else " " + str(rest)))
    for b in one_record_each(found, run_ids):
        print("BAD " + b)
        good = False
    print("%s in %d runs" % ("OPTIONS ACTIVE" if good and n else "OPTIONS NOT CONFIRMED", n))
    return 0 if good and n else 1


def main():
    if sys.argv[1:2] == ["--from-records"]:   # --from-records LIMIT EVENTS_PER_RUN drop|none RUN_LIST DIR...
        if len(sys.argv) < 7 or sys.argv[4] not in ("drop", "none"):
            sys.exit("--from-records LIMIT EVENTS_PER_RUN drop|none RUN_LIST DIR...")
        expected = [int(x) for x in open(sys.argv[5]).read().split()]
        return from_records(sys.argv[6:], float(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "drop", expected)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--g4", required=True)
    ap.add_argument("--ref-g4", required=True)
    ap.add_argument("--runs", nargs="+", type=int, required=True)
    ap.add_argument("--walk", choices=["gamma", "neutron", "both", "none"], required=True)
    ap.add_argument("--limit", type=float, required=True)
    ap.add_argument("--null-field", metavar="PREFIXES", help="the prefixes given to Geant4, comma-separated")
    ap.add_argument("--uniform-field", action="store_true")
    ap.add_argument("--dropped-below", type=float, metavar="MEV", help="limit of --em-settings emin=MEV,born=1")
    ap.add_argument("--drop-settings", metavar="TEXT", help="limits per calorimeter as given to --em-settings, or none")
    ap.add_argument("--official", action="store_true", help="--late-finish hit, --electron-manager lean and --zero-field on")
    ap.add_argument("--threads", type=int, help="threads per run, for the field options")
    ap.add_argument("--events", type=int, default=64)
    ap.add_argument("--run-events", type=int, default=1280, help="events of a run, for the condition on late hits with --official")
    ap.add_argument("--ref-summaries")
    ap.add_argument("--test-summaries")
    ap.add_argument("--json")
    a = ap.parse_args()
    if (a.null_field or a.uniform_field or a.official) and not a.threads:
        ap.error("the field options and --official need --threads")
    particles = ["gamma", "neutron"] if a.walk == "both" else [] if a.walk == "none" else [a.walk]
    tables = None
    if a.ref_summaries and a.test_summaries:
        import pandas as pd
        tables = [pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(os.path.join(d, "*.parquet")))])
                  for d in (a.ref_summaries, a.test_summaries)]
    out, good = [], True
    for r in a.runs:
        row = {"run": r}
        with open(os.path.join(a.g4, "run_%d" % r, "ddsim.log"), errors="replace") as f:
            log = f.read()
        ok = True
        for p in particles:
            m = re.search(r"^G5_SLAB_WALK %s tracks=\d+ geant4_steps=\d+ walks=(\d+) planes_crossed=(\d+)" % p, log, re.M)
            row["walks_" + p] = int(m.group(1)) if m else 0
            ok = ok and bool(m) and int(m.group(1)) > 0 and int(m.group(2)) > 0
        if a.null_field:
            found, every = null_field_lines(log, a.null_field, a.threads)
            row["null_field_lines"] = found
            ok = ok and every
        if a.dropped_below:
            row["electrons_dropped"] = dropped_electrons(log, a.dropped_below, a.threads)
            ok = ok and row["electrons_dropped"] > 0
        if a.drop_settings:
            row["electrons_dropped"] = drop_per_calorimeter(log, a.drop_settings, a.threads)
            ok = ok and row["electrons_dropped"] != 0
        if a.official:
            row["official_options"] = official_options(log, a.threads)
            ok = ok and row["official_options"]
        if a.uniform_field:
            row["threads_uniform_field"] = len(re.findall(r"G5_UNIFORM set [1-9]\d* subtrees", log))
            ok = ok and row["threads_uniform_field"] == a.threads
        for side, d in (("test", a.g4), ("stock", a.ref_g4)):
            n, late, latest = late_hits(os.path.join(d, "run_%d" % r, "edm4hep.root"), a.events, a.limit + 0.5)
            row.update({side + "_hits": n, side + "_late_hits": late, side + "_latest_ns": round(latest, 3)})
        share = {x: row[x + "_late_hits"] / max(row[x + "_hits"], 1) for x in ("test", "stock")}
        if a.official:
            few, row["finishing_tracks_expected"], row["actions_with_limit"] = late_hits_finish(log, a.limit, a.threads, row["test_late_hits"], a.events, a.run_events)
        else:
            few = share["test"] < 1e-3 * share["stock"]
        ok = ok and row["test_hits"] > 0 and row["stock_late_hits"] > 0 and few
        if tables:
            x, y = (t[t["run"] == r].set_index("gen_event")[QUANTITIES].sort_index() for t in tables)
            row["paired_events"] = len(x.index.intersection(y.index))
            row["events_differing"] = {q: int((x[q] != y[q]).sum()) for q in QUANTITIES} if x.index.equals(y.index) else None
            ok = ok and len(x) > 0 and row["events_differing"] is not None and min(row["events_differing"].values()) > 0
        row["ok"] = ok
        good = good and ok
        out.append(row)
        print(json.dumps(row))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)
    print("OPTIONS ACTIVE in all %d runs%s" % (len(out), "" if tables else " (summaries not compared)") if good else "OPTIONS NOT CONFIRMED")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
