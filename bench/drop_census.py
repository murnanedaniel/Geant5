#!/usr/bin/env python3
"""What a rule for dropping secondary electrons removes, from the files of G5DropCensus (docs/benchmarks/em_settings.md).

  drop_census.py pack <out.npz> <directory with drop_*.bin>...            one file per sample
  drop_census.py rules <sample.npz>[,..] <name>=<rule> ... [--json f]     loss per calorimeter, below and above the threshold
  drop_census.py where <sample.npz>[,..] <rule> [--json f]                the same loss by plate, layer, process and energy of the electron

A rule is written as the options of --em-settings: born_eb=0.3,deep_ee=1,factor=1. born_*: every electron below this energy (MeV) is dropped. deep_*: only if
factor * range < distance to the surface of its plate. The outermost dropped electron takes everything that descends from it.

Every number is a comparison of the same cells with and without the deposits of the dropped electrons. So the error is that of the sample of
events for a fixed set of interactions, and not that of two runs with other random numbers. A cell with no contribution left is gone.
Thresholds: 50 keV in the ECal and 250 keV in the HCal. A cell that falls below its threshold counts as lost above and as gained below.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

CALO = ["ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap"]
SHORT = ["eb", "ee", "hb", "he"]
THRESHOLD = np.array([50e-6, 50e-6, 250e-6, 250e-6])
CELL = np.dtype([("coll", "<i4"), ("n", "<i4"), ("id", "<u8"), ("e", "<f8")])
CAND = np.dtype([("outer", "<i4"), ("calo", "<i4"), ("process", "<i4"), ("plate", "<i4"), ("e", "<f4"), ("d", "<f4"), ("range", "<f4"), ("r", "<f4"), ("z", "<f4"), ("unused", "<f4")])
DEP = np.dtype([("cell", "<i4"), ("cand", "<i4"), ("n", "<i4"), ("unused", "<i4"), ("e", "<f8")])
QUANTITIES = ["cells", "energy", "cells above", "energy above", "cells below", "energy below", "low cells in layer 1"]


def pack(out, tops):
    cells, cands, deps, sizes = [], [], [], []
    info = []
    names = {}
    for top in tops:
        files = sorted(glob.glob(os.path.join(top, "**", "drop_*.bin"), recursive=True))
        if not files:
            sys.exit("no census in " + top)
        for f in files:
            j = json.load(open(f[:-4] + ".json"))
            local = {int(k): names.setdefault(v, len(names)) for k, v in j["process"].items()}
            plates = {int(k): v for k, v in j["plates"].items()}
            if info and info[0]["plates"] != plates:
                sys.exit("other plate numbers in " + f)
            info.append({"events": j["events"], "all": j["all"], "plates": plates, "ratio_edges": j["ratio_edges"], **{k: np.array(j[k]) for k in ("tracks", "steps", "ns")}})
            raw = open(f, "rb").read()
            at = n = 0
            while at < len(raw):
                magic, event, nc, nk, nd = np.frombuffer(raw, "<i4", 5, at)
                if magic != 0x47354443:
                    sys.exit("%s: no block at byte %d" % (f, at))
                at += 20
                got = []
                for t, k in ((CELL, nc), (CAND, nk), (DEP, nd)):
                    got.append(np.frombuffer(raw, t, k, at).copy())
                    at += t.itemsize * int(k)
                got[1]["process"] = [local[p] for p in got[1]["process"]]
                cells.append(got[0]); cands.append(got[1]); deps.append(got[2]); sizes.append((nc, nk, nd)); n += 1
            if n != j["events"]:
                sys.exit("%s: %d blocks, %d events" % (f, n, j["events"]))
    np.savez_compressed(out, cells=np.concatenate(cells), cands=np.concatenate(cands), deps=np.concatenate(deps), sizes=np.array(sizes, dtype=np.int64),
                        processes=np.array(sorted(names, key=names.get)), plates=json.dumps(info[0]["plates"]), ratio_edges=np.array(info[0]["ratio_edges"]),
                        all=np.sum([i["all"] for i in info], 0), **{k: np.sum([i[k] for i in info], 0).reshape(4, 30, 12) for k in ("tracks", "steps", "ns")})
    print("%d events, %.0f cells, %.0f electrons with a deposit, %.1f deposits per event" % (len(sizes), *(np.mean(sizes, 0))))


class Sample:
    def __init__(self, spec):
        f = [np.load(p) for p in spec.split(",")]
        if any(x["plates"] != f[0]["plates"] or list(x["processes"]) != list(f[0]["processes"]) for x in f):
            names = sorted({str(p) for x in f for p in x["processes"]})
        else:
            names = [str(p) for p in f[0]["processes"]]
        self.processes = names
        self.plates = {int(k): v for k, v in json.loads(str(f[0]["plates"])).items()}
        c, k, d, self.sizes = [], [], [], np.concatenate([x["sizes"] for x in f])
        offset = np.zeros(2, np.int64)
        for x in f:
            xc, xk, xd, s = x["cells"], x["cands"].copy(), x["deps"], x["sizes"]
            xk["process"] = np.array([names.index(str(p)) for p in x["processes"]])[xk["process"]]
            start = np.concatenate([[[0, 0, 0]], np.cumsum(s, 0)])[:-1] + np.array([offset[0], offset[1], 0])
            outer = xk["outer"].astype(np.int64)
            outer[outer >= 0] += np.repeat(start[:, 1], s[:, 1])[outer >= 0]
            c.append(xc); k.append((xk, outer)); d.append((xd, xd["cell"] + np.repeat(start[:, 0], s[:, 2]), xd["cand"] + np.repeat(start[:, 1], s[:, 2])))
            offset += s[:, :2].sum(0)
        self.cells = np.concatenate(c)
        self.cand, self.outer = np.concatenate([x[0] for x in k]), np.concatenate([x[1] for x in k])
        self.dep, self.dcell, self.dcand = (np.concatenate([x[i] for x in d]) for i in range(3))
        self.event = np.repeat(np.arange(len(self.sizes)), self.sizes[:, 0])
        self.layer = ((self.cells["id"] >> np.uint64(16)) & np.uint64(63)).astype(int)
        self.n = {q: sum(x[q] for x in f) for q in ("tracks", "steps", "ns", "all")}
        self.edges = f[0]["ratio_edges"]

    def dropped(self, rule):
        """For every candidate the outermost dropped one around it, itself included, or -1."""
        any_, deep, factor = rule
        k = self.cand
        mine = (k["e"] < any_[k["calo"]]) | ((k["e"] < deep[k["calo"]]) & (factor * k["range"] < k["d"]))
        root = np.where(mine, np.arange(len(k)), -1)
        # Outer candidates come first, so a pass per generation is enough.
        while True:
            up = np.where(self.outer >= 0, root[self.outer], -1)
            new = np.where(up >= 0, up, root)
            if (new == root).all():
                return root
            root = new

    def counts(self, e, there):
        """Per event and calorimeter, the seven quantities."""
        c, over = self.cells["coll"], e > THRESHOLD[self.cells["coll"]]
        at = self.event * 4 + c
        f = lambda w: np.bincount(at, weights=w * there, minlength=4 * len(self.sizes)).reshape(-1, 4)
        low = (self.layer == 1) & (e < 2 * THRESHOLD[c])
        return np.stack([f(1.0), f(e), f(over), f(over * e), f(~over), f(~over * e), f(low)], -1)

    def apply(self, rule):
        out = self.dropped(rule)[self.dcand] >= 0
        m = len(self.cells)
        e = self.cells["e"] - np.bincount(self.dcell[out], weights=self.dep["e"][out], minlength=m)
        left = self.cells["n"] - np.bincount(self.dcell[out], weights=self.dep["n"][out], minlength=m)
        if left.min() < 0:
            sys.exit("a cell lost more contributions than it had")
        return np.where(left > 0, np.maximum(e, 0), 0), left > 0


def parse(text):
    any_, deep, factor = np.zeros(4), np.zeros(4), 1.0
    for item in text.split(",") if text not in ("", "none") else []:
        k, v = item.split("=")
        if k == "factor":
            factor = float(v)
        else:
            (any_ if k.startswith("born_") else deep)[SHORT.index(k[5:])] = float(v)
    return any_, deep, factor


def ratio(a, b):
    """Shift in % of the sums and its error over the events."""
    r = b.sum() / a.sum()
    return 100 * (r - 1), 100 * np.std(b - r * a, ddof=1) * np.sqrt(len(a)) / a.sum()


def steps_saved(n, edges, rule):
    """Share of tracks, steps and tracking time of the dropped electrons. Bins that the rule cuts through count in part, by the middle of the bin."""
    any_, deep, factor = rule
    e = 10 ** ((np.arange(30) + 0.5) / 10 - 2)
    edge = np.concatenate([[0], edges, [np.inf]])
    keep = np.zeros((4, 30, 12), bool)
    for c in range(4):
        keep[c] |= (e < any_[c])[:, None]
        keep[c] |= (e < deep[c])[:, None] & (edge[:-1] >= factor * 0.999)[None, :]
    return {q: [100 * float(n[q][c][keep[c]].sum() / n["all"][i]) for c in range(4)] for i, q in enumerate(("tracks", "steps", "ns"))}


def rules(files, texts):
    """The files are read one at a time, and their counts per event are put together."""
    ref, got, n, edges = [], {t: [] for t in texts}, None, None
    for f in files:
        s = Sample(f)
        ref.append(s.counts(s.cells["e"], np.ones(len(s.cells))))
        for t in texts:
            got[t].append(s.counts(*s.apply(parse(t.partition("=")[2]))))
        n = s.n if n is None else {q: n[q] + s.n[q] for q in n}
        edges = s.edges
    ref = np.concatenate(ref)
    out = {"events": len(ref), "reference": {c: dict(zip(QUANTITIES, map(float, ref[:, i].mean(0)))) for i, c in enumerate(CALO)}, "rules": {}}
    for text in texts:
        name, _, rule = text.partition("=")
        g = np.concatenate(got[text])
        saved = steps_saved(n, edges, parse(rule))
        o = out["rules"][name] = {"rule": rule, "saved": saved, "shift": {}}
        print("\n%s: %s\n  share of steps %s = %.2f%%, of tracking time %s = %.2f%%" % (name, rule, "+".join("%.2f" % v for v in saved["steps"]), sum(saved["steps"]),
                                                                                     "+".join("%.2f" % v for v in saved["ns"]), sum(saved["ns"])))
        for i, c in enumerate(CALO):
            o["shift"][c] = {q: ratio(ref[:, i, j], g[:, i, j]) for j, q in enumerate(QUANTITIES)}
            print("  %-11s %s" % (c, "  ".join("%s %+.3f(%.3f)" % (q, *v) for q, v in o["shift"][c].items())))
    return out


def where(files, text):
    """Cells that vanish or fall below the threshold, and energy lost, by the dropped electron with the largest deposit in the cell."""
    rule = parse(text)
    ev, sums = 0, {}

    def add(title, x, j, values):
        sums.setdefault(title, {}).setdefault(x, np.zeros((4, 3)))[j] += values

    for f in files:
        s = Sample(f)
        root = s.dropped(rule)[s.dcand]
        e, there = s.apply(rule)
        before, c, k = s.cells["e"], s.cells["coll"], s.cand
        over = before > THRESHOLD[c]
        fell = over & ~(there & (e > THRESHOLD[c]))
        ev += len(s.sizes)
        m = root >= 0
        cell, r, de = s.dcell[m], root[m], s.dep["e"][m]
        order = np.lexsort((-de, cell))
        hit, first = np.unique(cell[order], return_index=True)
        main = r[order][first]   # for the cells in hit
        for title, label, value in (
                ("plate in", CALO, k["calo"]), ("process", s.processes, k["process"]),
                ("energy MeV", ["<0.03", "0.03-0.1", "0.1-0.2", "0.2-0.3", "0.3-0.5", "0.5-1", "1-"], np.digitize(k["e"], [0.03, 0.1, 0.2, 0.3, 0.5, 1])),
                ("distance/range", ["<0.5", "0.5-1", "1-1.5", "1.5-3", "3-10", "10-"], np.digitize(k["d"] / k["range"], [0.5, 1, 1.5, 3, 10]))):
            for i, x in enumerate(label):
                for j in range(4):
                    a = hit[(value[main] == i) & (c[hit] == j)]
                    add(title, x, j, [(~there[a]).sum(), fell[a].sum(), de[(value[r] == i) & (c[cell] == j)].sum() * 1e6])
        lost = before[hit] - np.where(there[hit], e[hit], 0)
        for l in np.unique(s.layer[hit]):
            for j in range(4):
                a = (c[hit] == j) & (s.layer[hit] == l)
                add("cell layer", int(l), j, [(~there[hit[a]]).sum(), fell[hit[a]].sum(), lost[a].sum() * 1e6])
    print("%d events, rule %s. Per event: cells that vanish, cells that fall below the threshold, keV lost" % (ev, text))
    for title, t in sums.items():
        print("\n%-16s" % title + "".join("%30s" % x for x in CALO))
        for x in sorted(t) if title == "cell layer" else t:
            if t[x].any():
                print("%-16s" % x + "".join("%12.3f %7.3f %9.2f" % tuple(v / ev) for v in t[x]))
    return {"rule": text, "events": ev, "tables": {title: {str(x): (v / ev).tolist() for x, v in t.items()} for title, t in sums.items()}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["pack", "rules", "where"])
    ap.add_argument("args", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.mode == "pack":
        return pack(a.args[0], a.args[1:])
    files = a.args[0].split(",")
    out = rules(files, a.args[1:]) if a.mode == "rules" else where(files, a.args[1])
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
