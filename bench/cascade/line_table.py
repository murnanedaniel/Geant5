#!/usr/bin/env python3
"""Line-level profile of the particle records and type lookups in the cascade (docs/benchmarks/bertini_inner_loops.md, measurement 1).

  line_table.py STACKS [--top N] [--json OUT]

STACKS is the output of `inline_stacks.py --lines`. Samples are those under G4CascadeInterface::ApplyYourself, and a sample belongs to the
records or the type lookups when its leaf function matches the classes of bound.py. For each of the two parts the script lists:
  - the leaf, as function and source line, which tells the operation that ran (a unit conversion, a setter, a copy, a comparison);
  - the caller, the first frame above the leaf outside both classes and outside CLHEP, with the line of its call, which tells the
    Bertini code that asked for the operation.
Counts are samples; shares are of all cascade samples.
"""
import argparse, collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bound  # noqa: E402


def samples(path):
    """Yields each sample as a list of (function name, source position), leaf first."""
    cur = []
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s:
                if cur:
                    yield cur
                    cur = []
                continue
            body = s.split(None, 1)[1] if len(s.split(None, 1)) > 1 else s
            pos = ""
            if " @ " in body:
                body, _, pos = body.rpartition(" @ ")
            cur.append((body.rsplit(" (", 1)[0], pos))
    if cur:
        yield cur


def has_line(pos):
    """True if addr2line gave a file and a line number, not '??' or ':?'."""
    f, _, ln = pos.rpartition(":")
    return bool(f) and "?" not in f and ln.split()[0].isdigit() if ln.split() else False


def short(pos):
    """The last two path parts of file:line."""
    return "/".join(pos.split("/")[-2:]) if pos else "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stacks")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--json")
    a = ap.parse_args()
    parts = {"records": bound.LEAF_RECORDS, "types": bound.LEAF_TYPES}
    leaf = {k: collections.Counter() for k in parts}
    caller = {k: collections.Counter() for k in parts}
    total = {k: 0 for k in parts}
    n_casc = n_nopos = 0
    for st in samples(a.stacks):
        names = [n for n, _ in st]
        top = next((i for i, n in enumerate(names) if bound.ENTRY in n), None)
        if top is None:
            continue
        n_casc += 1
        lf = bound.fname(names[0])
        n_nopos += not has_line(st[0][1])
        for k, rx in parts.items():
            if not rx.search(lf):
                continue
            total[k] += 1
            leaf[k][(lf, short(st[0][1]))] += 1
            c = next(((bound.fname(n), short(p)) for n, p in st[1:top + 1]
                      if not (bound.LEAF_RECORDS.search(bound.fname(n)) or bound.LEAF_TYPES.search(bound.fname(n))
                              or bound.fname(n).startswith("CLHEP::"))), ("?", "?"))
            caller[k][c] += 1
    w = sys.stdout.write
    w("cascade samples %d, leaf without source line %d\n" % (n_casc, n_nopos))
    out = {"cascade_samples": n_casc, "leaf_without_line": n_nopos}
    for k in parts:
        w("\n## %s: %d samples, %.1f%% of the cascade\n" % (k, total[k], 100.0 * total[k] / max(n_casc, 1)))
        for title, ctr in (("leaf", leaf[k]), ("caller", caller[k])):
            w("\n| %s function | line | samples | share of cascade |\n|---|---|---|---|\n" % title)
            for (fn, pos), v in ctr.most_common(a.top):
                w("| `%s` | %s | %d | %.2f%% |\n" % (fn, pos, v, 100.0 * v / max(n_casc, 1)))
        out[k] = {"samples": total[k],
                  "leaf": [[fn, pos, v] for (fn, pos), v in leaf[k].most_common()],
                  "caller": [[fn, pos, v] for (fn, pos), v in caller[k].most_common()]}
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
