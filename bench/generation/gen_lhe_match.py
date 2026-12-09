#!/usr/bin/env python3
"""How many parton-level events two generation runs share.

    gen_lhe_match.py <a.lhe.gz> <b.lhe.gz> [--digits N] [--json out.json]

An event is identified by its particle records: identity, status, mothers, colour lines and the five
momentum fields (px, py, pz, E, m). The event weight, the lifetime and the spin fields are not part of
the key. With --digits N the momenta are rounded to N significant digits first, so that two builds of the
same code that differ in the last digits still match. Events are matched as multisets: a key that occurs
twice in one file and once in the other counts one shared event. The script prints the number of events
in each file, the number of shared events and, per file, the sum of weights of its shared and unshared
events. It stops on an event block it cannot read.
"""
import argparse
import collections
import gzip
import json


def events(path, digits):
    """Yields (weight, key) per <event> block: the header line, then exactly NUP particle lines."""
    with gzip.open(path, "rt", errors="replace") as f:
        lines = iter(f)
        for line in lines:
            if not line.lstrip().startswith("<event"):
                continue
            body = []
            for inner in lines:
                s = inner.strip()
                if s.startswith("</event"):
                    break
                if s and not s.startswith("#") and not s.startswith("<"):
                    body.append(s.split())
                elif s.startswith("<") and body:
                    # a nested block (weights, scales) after the particles: skip to the end of the event
                    for rest in lines:
                        if rest.strip().startswith("</event"):
                            break
                    break
            if not body:
                raise SystemExit(f"{path}: empty event block")
            head = body[0]
            n = int(head[0])
            if len(body) < 1 + n or any(len(c) < 11 for c in body[1:1 + n]):
                raise SystemExit(f"{path}: event with {n} particles has a short or missing particle record")
            parts = []
            for c in body[1:1 + n]:
                mom = c[6:11]
                if digits:
                    mom = [f"{float(x):.{digits - 1}e}" for x in mom]
                parts.append(tuple(c[:6]) + tuple(mom))
            yield float(head[2]), tuple(parts)


def load(path, digits):
    weights = collections.defaultdict(list)
    n = 0
    for w, key in events(path, digits):
        weights[key].append(w)
        n += 1
    return n, weights


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--digits", type=int, default=0)
    ap.add_argument("--json")
    a = ap.parse_args()
    na, wa = load(a.a, a.digits)
    nb, wb = load(a.b, a.digits)
    shared = 0
    sums = {"shared_a": 0.0, "only_a": 0.0, "shared_b": 0.0, "only_b": 0.0}
    for key in set(wa) | set(wb):
        la, lb = wa.get(key, []), wb.get(key, [])
        k = min(len(la), len(lb))
        shared += k
        # the first k copies of a key on each side are the shared ones
        sums["shared_a"] += sum(la[:k])
        sums["only_a"] += sum(la[k:])
        sums["shared_b"] += sum(lb[:k])
        sums["only_b"] += sum(lb[k:])
    out = {
        "a": {"file": a.a, "events": na, "sum_weights": sums["shared_a"] + sums["only_a"]},
        "b": {"file": a.b, "events": nb, "sum_weights": sums["shared_b"] + sums["only_b"]},
        "digits": a.digits,
        "shared_events": shared,
        "shared_fraction_of_a": shared / na if na else None,
        "shared_fraction_of_b": shared / nb if nb else None,
        "sum_weights_shared_a": sums["shared_a"],
        "sum_weights_shared_b": sums["shared_b"],
        "sum_weights_only_a": sums["only_a"],
        "sum_weights_only_b": sums["only_b"],
    }
    print(json.dumps(out, indent=1))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
