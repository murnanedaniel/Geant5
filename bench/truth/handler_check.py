#!/usr/bin/env python3
"""Links of a run with the truncated truth record against the stock record projected to the same rule.

    handler_check.py <stock pool> <handler pool> [--json out.json] [--workers N]      (in the image)

Both pools hold w000/edm4hep.root ... with the same events (gate of bench/jobs/buildopt_role.sh with
G5_KEEP_GATE_OUTPUT=1). The expected record is built from the stock file alone: a particle is kept if it is from
the generator, or born inside the entry cylinder (r <= 1250 mm, |z| <= 3200 mm), or if it made a hit in one of the six
inner tracker readouts. A link goes to the particle itself or to its nearest kept ancestor. Then, for every hit and
contribution, the particle the handler wrote is compared with the expected one by PDG code, production vertex
and momentum, bit for bit. The hits themselves are compared by bench/gate/bitwise.py.
"""
import argparse
import collections
import concurrent.futures
import glob
import json
import os

import numpy as np

INNER = ["PixelBarrelReadout", "PixelEndcapReadout", "ShortStripBarrelReadout", "ShortStripEndcapReadout",
         "LongStripBarrelReadout", "LongStripEndcapReadout"]
OTHER = ["MuonBarrelHits", "MuonEndcapHits", "ECalBarrelCollectionContributions", "ECalEndcapCollectionContributions",
         "HCalBarrelCollectionContributions", "HCalEndcapCollectionContributions"]
P = "MCParticles/MCParticles."
COLS = ["PDG", "generatorStatus", "vertex.x", "vertex.y", "vertex.z", "momentum.x", "momentum.y", "momentum.z",
        "parents_begin", "parents_end", "endpoint.x", "endpoint.y", "endpoint.z"]


def load(path):
    import uproot
    t = uproot.open(path)["events"]
    d = {c: t[P + c].array(library="np") for c in COLS}
    d["parents"] = t["_MCParticles_parents/_MCParticles_parents.index"].array(library="np")
    d["n"] = t["EventHeader/EventHeader.eventNumber"].array(library="np")
    for n in INNER + OTHER:
        d[n] = t["_%s_particle/_%s_particle.index" % (n, n)].array(library="np")
    return d


def key(d, e):
    return np.rec.fromarrays([np.asarray(d[c][e]) for c in COLS[:1] + COLS[2:8]])


def one(pair):
    a, b = load(pair[0]), load(pair[1])
    c = collections.Counter()
    seen = set()
    at = {}
    for i in range(len(b["n"])):
        at.setdefault(int(b["n"][i][0]), i)
    for e in range(len(a["n"])):
        ev = int(a["n"][e][0])
        f = at[ev]  # a threaded run stores the events in completion order
        if ev in seen:
            continue
        seen.add(ev)
        n = len(a["PDG"][e])
        r = np.hypot(a["vertex.x"][e], a["vertex.y"][e])
        keep = (a["generatorStatus"][e] != 0) | ((r <= 1250) & (np.abs(a["vertex.z"][e]) <= 3200))
        for name in INNER:
            i = a[name][e]
            keep[i[i >= 0]] = True
        pb, pe, par = a["parents_begin"][e], a["parents_end"][e], a["parents"][e]
        tgt = np.where(keep, np.arange(n), -2)
        for i in range(n):
            path = []
            j = i
            while tgt[j] == -2:
                path.append(j)
                if pb[j] == pe[j]:
                    tgt[j] = -1
                    break
                j = int(par[pb[j]])
            tgt[path] = tgt[j]
        ka, kb = key(a, e), key(b, f)
        c["events"] += 1
        c["particles stock"] += n
        c["particles expected"] += int(keep.sum())
        c["particles handler"] += len(kb)
        sa, sb = collections.Counter(ka[keep].tolist()), collections.Counter(kb.tolist())
        c["expected, not in handler"] += sum((sa - sb).values())
        c["in handler, not expected"] += sum((sb - sa).values())
        # The extra particles in the stock record: where they were born, and which hits they made there.
        extra = set((sb - sa).keys())
        direct = {}
        for name in INNER + OTHER:
            direct.setdefault("inner" if name in INNER else "muon" if name.startswith("Muon") else "calo", set()).update(
                a[name][e][a[name][e] >= 0].tolist())
        rend = np.hypot(a["endpoint.x"][e], a["endpoint.y"][e])
        for i, k in enumerate(ka.tolist()):
            if k in extra:
                c["extra, in stock record"] += 1
                c["extra, born outside"] += int(not (r[i] <= 1250 and abs(a["vertex.z"][e][i]) <= 3200))
                c["extra, ends inside"] += int(rend[i] <= 1250 and abs(a["endpoint.z"][e][i]) <= 3200)
                for d in direct:
                    c["extra, %s hits" % d] += int(i in direct[d])
        for name in INNER + OTHER:
            x, y = a[name][e], b[name][f]
            if len(x) != len(y):
                raise RuntimeError("event %d: %s has %d and %d links" % (ev, name, len(x), len(y)))
            ok = x >= 0
            c["links " + name] += len(x)
            c["unlinked " + name] += int((~ok).sum())
            t = tgt[x[ok]]
            good = (t >= 0) & (y[ok] >= 0)
            bad = ka[t[good]] != kb[y[ok][good]]
            c["different " + name] += int((~good).sum()) + int(np.sum(bad))
            c["different, link to an extra particle"] += sum(1 for k in kb[y[ok][good][bad]].tolist() if k in extra)
            c["moved " + name] += int(np.sum(t != x[ok]))
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("handler")
    ap.add_argument("--json")
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.stock, "*", "edm4hep.root")))
    pairs = [(f, os.path.join(a.handler, os.path.basename(os.path.dirname(f)), "edm4hep.root")) for f in files]
    tot = collections.Counter()
    with concurrent.futures.ProcessPoolExecutor(a.workers) as ex:
        for c in ex.map(one, pairs):
            tot.update(c)
    for k in ("events", "particles stock", "particles expected", "particles handler", "expected, not in handler",
              "in handler, not expected", "extra, in stock record", "extra, born outside", "extra, ends inside",
              "extra, inner hits", "extra, muon hits", "extra, calo hits", "different, link to an extra particle"):
        print("%-38s %d" % (k, tot[k]))
    print("%-36s %10s %10s %10s" % ("link", "links", "moved", "different"))
    for n in INNER + OTHER:
        print("%-36s %10d %10d %10d" % (n, tot["links " + n], tot["moved " + n], tot["different " + n]))
    if a.json:
        json.dump(dict(tot), open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
