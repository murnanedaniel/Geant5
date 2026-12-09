#!/usr/bin/env python3
"""How many parton-level events two generation runs share.

    gen_lhe_match.py <a.lhe.gz> <b.lhe.gz> [--digits N] [--json out.json]

An event is identified by its particle lines (identities, status, mothers, colour, momenta). With
--digits N the momenta are rounded to N significant digits first, so that two builds of the same code
that differ in the last digits still match. The script prints the number of events in each file, the
number of identical events, and the sum of weights of the shared and of the unshared events.
"""
import argparse
import collections
import gzip
import json


def events(path, digits):
    with gzip.open(path, "rt", errors="replace") as f:
        inside = False
        for line in f:
            s = line.strip()
            if s.startswith("<event"):
                inside, head, parts = True, None, []
                continue
            if not inside:
                continue
            if s.startswith("</event") or s.startswith("<") or s.startswith("#"):
                if head is not None:
                    yield head, tuple(parts)
                    head = None
                inside = not s.startswith("</event") and inside
                if s.startswith("</event"):
                    inside = False
                continue
            if head is None:
                head = s.split()
                n = int(head[0])
                continue
            if len(parts) < n:
                c = s.split()
                mom = c[6:11]
                if digits:
                    mom = [f"{float(x):.{digits - 1}e}" for x in mom]
                parts.append(tuple(c[:6]) + tuple(mom))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--digits", type=int, default=0)
    ap.add_argument("--json")
    a = ap.parse_args()
    out = {}
    keys = []
    for name, path in (("a", a.a), ("b", a.b)):
        c = collections.Counter()
        w = collections.defaultdict(float)
        n = 0
        sw = 0.0
        for head, parts in events(path, a.digits):
            c[parts] += 1
            w[parts] += float(head[2])
            n += 1
            sw += float(head[2])
        keys.append((c, w))
        out[name] = {"file": path, "events": n, "sum_weights": sw}
    (ca, wa), (cb, wb) = keys
    shared = sum(min(v, cb[k]) for k, v in ca.items() if k in cb)
    out["digits"] = a.digits
    out["shared_events"] = shared
    out["shared_fraction_of_a"] = shared / out["a"]["events"] if out["a"]["events"] else None
    out["shared_fraction_of_b"] = shared / out["b"]["events"] if out["b"]["events"] else None
    out["sum_weights_shared_a"] = sum(wa[k] for k in ca if k in cb)
    out["sum_weights_only_a"] = sum(wa[k] for k in ca if k not in cb)
    out["sum_weights_only_b"] = sum(wb[k] for k in cb if k not in ca)
    print(json.dumps(out, indent=1))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
