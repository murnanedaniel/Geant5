#!/usr/bin/env python3
"""Which tracker and muon hits does the time limit change? Reads the record of stack/ddsim_golden.py --hit-record.

    hit_record_check.py <run dir> [more dirs ...] --events E [--limit-on] [--record NAME] [--json out.json]

The file may hold an event twice; then both copies are compared and the event is counted once. A run dir holds one run of one thread: record/hits_0.bin, edm4hep.root (the file of the same run) and windowed.root (that file after
bench/window/readout_window --window 25). E is the number of events in each.

First the record has to reproduce the file. In every event and collection the hits with all their steps must have the
energy, time, position and path length of the file, in its order and with the same bits, and those inside 25 ns must be
the hits of windowed.root. Otherwise the exit code is 2 and the measurement does not count.

Then every hit is compared with the same hit up to the step that takes the track past 25.5 ns:
  changed  inside the window both ways, but the hit has later steps
  added    inside only without the later steps
  lost     inside only with them, or it has no earlier step at all
Pass (exit code 0): no tracker hit is affected, and fewer than 0.1% of the muon hits inside the window are. Every affected hit must end
past the limit and have less energy without the later steps. Exit code 1 otherwise.
--limit-on: the run had --late-limit 25.5. Then no hit may have a step past the limit. This tests the record itself.
"""
import argparse
import itertools
import json
import sys

import numpy as np
import uproot

C = 299.792458  # mm/ns, as in readout_window.cpp
COLUMNS = ["collection", "track", "pdg", "n", "n_cut", "tau_start", "tau_end", "e", "t", "x", "y", "z", "length", "e_cut", "t_cut", "x_cut", "y_cut", "z_cut", "length_cut"]
K = {c: i for i, c in enumerate(COLUMNS)}
FIELDS = [("eDep", "e"), ("time", "t"), ("position.x", "x"), ("position.y", "y"), ("position.z", "z"), ("pathLength", "length")]


class Invalid(Exception):
    pass


def read_record(path):
    """{event: (names, rows)}"""
    d, k, out = np.fromfile(path, dtype="<f8"), 0, {}
    while k < len(d):
        mark, event, rows, names = d[k: k + 4]
        if mark != -1 or int(event) in out:
            raise Invalid("%s: damaged record" % path)
        k += 4
        n = [d[k + 8 * i: k + 8 * i + 8].tobytes().split(b"\0")[0].decode() for i in range(int(names))]
        k += 8 * int(names)
        r = d[k: k + 19 * int(rows)]
        if len(r) != 19 * int(rows):
            raise Invalid("%s: cut off" % path)
        out[int(event)] = n, r.reshape(-1, 19)
        k += 19 * int(rows)
    return out


def stored(rows, cut=""):
    """Energy (GeV), time, position and path length as DD4hep writes them: position double, the others float."""
    get = lambda c: rows[:, K[c + cut]]
    return {"e": (get("e") / 1000.0).astype("<f4"), "t": get("t").astype("<f4"), "x": get("x"), "y": get("y"), "z": get("z"), "length": get("length").astype("<f4")}


def inside(s):
    return s["t"].astype("f8") - np.sqrt(s["x"] ** 2 + s["y"] ** 2 + s["z"] ** 2) / C <= 25.0


def same(a, b):
    return a.dtype == b.dtype and a.tobytes() == b.tobytes()


def collections(tree):
    """Names of the SimTrackerHit collections."""
    return sorted(k for k in tree.keys() if "/" not in k and tree[k].typename == "vector<edm4hep::SimTrackerHitData>")


def check_run(d, events, limit_on, tot, hits, name="record"):
    record = read_record(d + "/" + name + "/hits_0.bin")
    if sorted(record) != list(range(events)):
        raise Invalid("%s: the record holds the events %s" % (d, sorted(record)))
    full, part = [uproot.open(d + "/" + f)["events"] for f in ("edm4hep.root", "windowed.root")]
    # DD4hep can write an event twice (bench/chain/unique_events.py). Every copy is compared.
    numbers = [np.concatenate(t["EventHeader/EventHeader.eventNumber"].array(library="np")).tolist() for t in (full, part)]
    # The file numbers its events as the generator did, the record counts from 0. One thread: the same order.
    first = list(dict.fromkeys(numbers[0]))
    if numbers[0] != numbers[1] or len(first) != events:
        raise Invalid("%s: events %s and %s in the files" % (d, numbers[0], numbers[1]))
    entries = [first.index(n) for n in numbers[0]]
    cols = collections(full)
    if not cols or cols != collections(part):
        raise Invalid("%s: no tracker collections, or others after the window" % d)
    for e in range(events):
        unknown = set(record[e][0]) - set(cols)
        if unknown:
            raise Invalid("%s: collections only in the record: %s" % (d, unknown))
    for col in cols:
        read = lambda tree: {v: tree["%s/%s.%s" % (col, col, b)].array(library="np") for b, v in FIELDS}
        f, w = read(full), read(part)
        kind = "muon" if col.lower().startswith("muon") else "tracker"
        for k_entry, e in enumerate(entries):
            names, rows = record[e]
            # Two detectors can share a collection (the two muon endcaps). The record doesn't know which one the file holds first,
            # so both orders are tried, and one of them has to agree in every bit.
            groups = [rows[rows[:, 0] == k] for k, n in enumerate(names) if n == col]
            for order in itertools.permutations(groups):
                r = np.concatenate(list(order) + [rows[:0]])
                s = stored(r)
                if all(same(s[v], np.asarray(f[v][k_entry])) for v in s):
                    break
            c = stored(r, "_cut")
            for v in s:
                if not same(s[v], np.asarray(f[v][k_entry])):
                    raise Invalid("%s, event %d, %s: %s of %d recorded and %d written hits differs" % (d, e, col, v, len(r), len(f[v][k_entry])))
            i = inside(s)
            for v in s:
                if not same(s[v][i], np.asarray(w[v][k_entry])):
                    raise Invalid("%s, event %d, %s: other hits inside the window" % (d, e, col))
            if e in entries[:k_entry]:
                continue  # a second copy: compared, counted once
            n, m = r[:, K["n"]], r[:, K["n_cut"]]
            j = inside(c) & (m > 0)
            later = n > m
            if limit_on and later.any():
                raise Invalid("%s, event %d, %s: a hit with a step past the limit although the limit was on" % (d, e, col))
            t = tot[kind]
            t["hits"] += len(r)
            t["inside"] += int(i.sum())
            t["both_sides"] += int((later & (m > 0)).sum())
            t["started_late"] += int((m == 0).sum())
            if (m == 0).any():
                low = (s["t"].astype("f8") - np.sqrt(s["x"] ** 2 + s["y"] ** 2 + s["z"] ** 2) / C)[m == 0].min()
                t["lowest_time_started_late"] = min(t["lowest_time_started_late"], float(low))
            for k in np.nonzero(later & (i | j))[0]:
                what = "changed" if i[k] and j[k] else "added" if j[k] else "lost"
                t[what] += 1
                row = dict(zip(COLUMNS, r[k].tolist()))
                row["stored_fields_differ"] = any(not same(s[v][k:k + 1], c[v][k:k + 1]) for v in s)
                row.update(kind=kind, what=what, name=col, run=d, event=e, explained=bool(row["tau_end"] > 25.5 and row["e"] > row["e_cut"] and m[k] < n[k]))
                hits.append(row)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--limit-on", action="store_true")
    ap.add_argument("--record", default="record", help="the directory of the record: record_visit and record_hit hold the rules of --late-finish")
    ap.add_argument("--json")
    a = ap.parse_args()
    tot = {k: dict(hits=0, inside=0, both_sides=0, started_late=0, lowest_time_started_late=1e9, changed=0, added=0, lost=0) for k in ("tracker", "muon")}
    hits = []
    for d in a.dirs:
        check_run(d, a.events, a.limit_on, tot, hits, a.record)
    if not all(t["inside"] for t in tot.values()):
        raise Invalid("no tracker or no muon hits inside the window")
    print("%d events: every hit of the record has the bits of the file, before and after the window" % (a.events * len(a.dirs)))
    for k, t in tot.items():
        t["affected_percent"] = 100.0 * (t["changed"] + t["added"] + t["lost"]) / t["inside"]
        x = [h for h in hits if h["kind"] == k and h["what"] == "changed"]
        t["largest_energy_change_percent"] = max([100 * (1 - h["e_cut"] / h["e"]) for h in x], default=0)
        t["largest_energy_change_kev"] = max([1000 * (h["e"] - h["e_cut"]) for h in x], default=0)
        t["largest_time_change_ns"] = max([abs(h["t"] - h["t_cut"]) for h in x], default=0)
        print(k, json.dumps(t))
    unexplained = sum(not h["explained"] for h in hits)
    ok = tot["tracker"]["changed"] + tot["tracker"]["added"] + tot["tracker"]["lost"] == 0 and tot["muon"]["affected_percent"] < 0.1 and not unexplained
    print("hits without the explanation: %d; affected hits with other stored bytes: %d of %d" % (unexplained, sum(h["stored_fields_differ"] for h in hits), len(hits)))
    print("verdict: %s" % ("PASS" if ok else "FAIL"))
    if a.json:
        json.dump({"events": a.events * len(a.dirs), "limit_on": a.limit_on, "totals": tot, "hits": hits, "pass": ok}, open(a.json, "w"), indent=1)
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Invalid as err:
        print("INVALID:", err)
        sys.exit(2)
