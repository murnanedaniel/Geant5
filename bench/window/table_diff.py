#!/usr/bin/env python3
"""Compare every column of the published tables of two chains, when the reference records more truth particles.

    table_diff.py <ref parquet dir> <cand parquet dir> --events E [--json out.json] [--show K] [--workers W]

The directories are those of the packaging stage: every table below them is compared. Both arms have to hold the same
events in the same order. Particle ids number the particles of an event, so one particle more in one arm changes ids
everywhere. The tool matches the particles of an event by their birth (PDG code, time, vertex and momentum, all exact,
in the order of the table) and translates the ids of the candidate. Every column of every event falls in one class:
  same       the stored values are the same, and ids mean the same particles
  renumbered a column of particle ids: the same after the translation
  subset     a column of the particle table: the same for the particles that both arms have
  moved      the same after every particle that only the reference has is replaced by its nearest relative that both have:
             the ancestor for hits, deposits and parents (by generation, then the lowest id), the descendants for daughters,
             which are compared as a set. Deposits of one particle in one cell are one entry, so deposits that move can
             join another entry. Only such a sum may differ, by one part in a million; every other energy is exact.
             For the number of a truth vertex: lower by at most the number of particles that the candidate lacks. This is
             a bound and not an exact check.
  stopped    end point, end momentum and simulator status. With a time limit the end is where the track was stopped. The
             status may differ only for a particle whose end differs or for a daughter of one. The file holds no end time, so
             the tool does not prove that a track was past the limit. It counts the particles.
  DIFFERENT  anything else. Each one is listed with its table, column and event.
Values are compared by type and by stored bits: 0.0 differs from -0.0, and two NaNs are the same only with the same bits.
Before that, each arm is checked alone: an id has to name a particle of its own event or be negative ("none"; for unsigned
numbers from 2^63), and a cell has to hold as many energies as particles, each particle once. Otherwise the exit code is 2.
Particles with the same birth (the same bits) are matched in the order of the table. The tool counts the groups of such particles
(twins) in the reference and, separately, the groups of which the candidate lacks some members or all.
Exit code 0 if nothing is DIFFERENT and no particle is only in the candidate, 1 otherwise, 2 if the tables cannot be compared.
"""
import argparse
import glob
import json
import math
import os
import struct
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pyarrow.types as pt

PARTICLE_TABLES = ("particles", "generator_particles")
ID_COLUMNS = {"particle_id", "particle_ids", "majority_particle_id", "contrib_particle_ids", "parent_id"}
RELATIVES = {"parent_ids", "daughter_ids"}
DEPOSITS = ("contrib_particle_ids", "contrib_energies")
BIRTH = ["pdg_id", "time", "vx", "vy", "vz", "px", "py", "pz"]
END = ["endpoint_x", "endpoint_y", "endpoint_z", "endpoint_px", "endpoint_py", "endpoint_pz"]
MISSING = -2**70  # no column can hold it
NONE = 2**63
KINDS = ["same", "renumbered", "subset", "moved", "stopped", "DIFFERENT"]


class Incomparable(Exception):
    pass


def tables(d):
    """{table name: file} of a packaged dataset of one chunk."""
    out = {}
    for f in sorted(glob.glob(os.path.join(d, "**", "*.parquet"), recursive=True)):
        name = os.path.basename(os.path.dirname(f))
        if name in out:
            raise Incomparable("two files of table %s in %s: pack the events as one chunk" % (name, d))
        out[name] = f
    if "particles" not in out:
        raise Incomparable("no particles table in %s" % d)
    return out


def events(path, lo, hi):
    """Rows lo to hi-1 of a file one by one, as {column: array of length 1}: one event each."""
    k = 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=4):
        for i in range(batch.num_rows):
            if lo <= k < hi:
                yield {c: batch.column(j).slice(i, 1) for j, c in enumerate(batch.schema.names)}
            k += 1
        if k >= hi:
            return


def val(row, col):
    return row[col][0].as_py()


def same_bits(a, b):
    """The same type, lengths, missing values and bits of two arrow arrays."""
    if a.type != b.type or len(a) != len(b):
        return False
    while True:
        if a.null_count or b.null_count:
            if not pc.is_null(a).equals(pc.is_null(b)):
                return False
            a, b = pc.drop_null(a), pc.drop_null(b)
        if not (pt.is_list(a.type) or pt.is_large_list(a.type)):
            break
        if not pc.list_value_length(a).equals(pc.list_value_length(b)):
            return False
        a, b = pc.list_flatten(a), pc.list_flatten(b)
    if not (pt.is_integer(a.type) or pt.is_floating(a.type)):
        return a.equals(b)
    return np.asarray(a).tobytes() == np.asarray(b).tobytes()


def equal(a, b):
    """Equal values after a translation of ids. Floats by their bits."""
    if isinstance(a, list) or isinstance(b, list):
        return isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return struct.pack("d", a) == struct.pack("d", b)
    return type(a) is type(b) and a == b


def flat(x):
    return [z for y in x for z in flat(y)] if isinstance(x, list) else [x]


def check_links(name, row, ids, arm):
    """Each arm alone: every id names a particle of the event, and the deposits of a cell are complete."""
    for col in row:
        if col in ID_COLUMNS or col in RELATIVES:
            lost = [p for p in flat(val(row, col)) if p is None or not (p < 0 or p >= NONE or p in ids)]
            if lost:
                raise Incomparable("%s, table %s, event %d: %s names no particle: %s" % (arm, name, val(row, "event_id"), col, lost[:3]))
    if name == "calo_cells" or any(c in row for c in DEPOSITS):
        if not all(c in row for c in DEPOSITS):
            raise Incomparable("%s, table %s: no deposits" % (arm, name))
        pp, ee = [val(row, c) for c in DEPOSITS]
        if pp is None or ee is None or len(pp) != len(ee) or any(p is None or e is None or len(p) != len(e) or len(set(p)) != len(p) or None in e for p, e in zip(pp, ee)):
            raise Incomparable("%s, table %s, event %d: deposits without a particle, or a particle twice in a cell" % (arm, name, val(row, "event_id")))


def nested(x, f):
    return [nested(y, f) for y in x] if isinstance(x, list) else f(x)


class Match:
    """The particles of one event in the two arms."""

    def __init__(self, x, y):
        waiting, self.merged = defaultdict(list), 0
        # Birth values by their bits, as everywhere else.
        def stored(t, c):  # the bytes of every value, at the width of the file
            a = pc.list_flatten(t[c])
            if a.null_count:
                raise Incomparable("a birth value is missing")
            a = np.asarray(a)
            return [a[i:i + 1].tobytes() for i in range(len(a))]
        keys = [list(zip(*[stored(t, c) for c in BIRTH])) for t in (x, y)]
        ids = [val(t, "particle_id") for t in (x, y)]
        for i in ids:
            if len(set(i)) != len(i):
                raise Incomparable("a particle id occurs twice in an event")
        size = defaultdict(int)
        for k, p in zip(keys[0], ids[0]):
            waiting[k].append(p)
            size[k] += 1
        self.to, self.only_cand = {}, set()
        for k, p in zip(keys[1], ids[1]):
            if waiting[k]:
                self.to[p] = waiting[k].pop(0)
            else:
                self.only_cand.add(p)
        self.only_ref = {p for v in waiting.values() for p in v}
        self.ids = set(ids[0]), set(ids[1])
        self.twins = sum(1 for n in size.values() if n > 1)
        self.ambiguous = sum(1 for k, v in waiting.items() if v and size[k] > len(v))
        self.twins_missing = sum(1 for k, v in waiting.items() if v and size[k] > 1 and size[k] == len(v))
        self.trivial = not self.only_ref and not self.only_cand and all(p == q for p, q in self.to.items())
        self.parents = dict(zip(ids[0], val(x, "parent_ids"))) if self.only_ref else {}
        self.daughters = dict(zip(ids[0], val(x, "daughter_ids"))) if self.only_ref else {}
        # Particles of the reference whose end differs, and their daughters.
        self.ended = set()
        if all(c in x for c in END):
            at = {self.to.get(p): k for k, p in enumerate(ids[1])}
            u, v = [val(x, c) for c in END], [val(y, c) for c in END]
            for k, p in enumerate(ids[0]):
                if p in at and any(not equal(a[k], b[at[p]]) for a, b in zip(u, v)):
                    self.ended.add(p)
            down = dict(zip(ids[0], val(x, "daughter_ids")))
            self.touched = self.ended | {d for p in self.ended for d in down[p]}

    def conv(self, p):
        return p if p < 0 or p >= NONE else self.to.get(p, MISSING)

    def up(self, p):
        """The nearest ancestor that both arms have."""
        level, seen = {p}, set()
        while level:
            good = [q for q in level if q not in self.only_ref]
            if good:
                return min(good)
            seen |= level
            level = {q for k in level for q in self.parents.get(k, [])} - seen
        return -1

    def down(self, p):
        """The nearest descendants that both arms have."""
        if p not in self.only_ref:
            return {p}
        return set().union(*[self.down(q) for q in self.daughters.get(p, [])])


def moved_deposits(x, y, m):
    """(all in order, cells with fewer entries): deposits of a particle that only the reference has go to its relative."""
    ids, energies = [val(x, c) for c in DEPOSITS]
    ids2, energies2 = [val(y, c) for c in DEPOSITS]
    merged = 0
    if len(ids) != len(ids2):
        return False, 0
    for pp, ee, qq, ff in zip(ids, energies, ids2, energies2):
        qq = [m.conv(q) for q in qq]
        if not m.only_ref.intersection(pp):
            if pp != qq or not equal(ee, ff):
                return False, 0
            continue
        parts = defaultdict(list)
        for p, e in zip(pp, ee):
            parts[m.up(p)].append(e)
        c = dict(zip(qq, ff))
        # Only a sum is rounded anew: a relative tolerance of 1e-6 and no absolute one.
        if parts.keys() != c.keys() or not all(math.isclose(sum(d), c[k], rel_tol=1e-6) if len(d) > 1 else equal(d[0], c[k]) for k, d in parts.items()):
            return False, 0
        merged += len(qq) < len(pp)
    return True, merged


def classify(name, col, x, y, m):
    """(class, u, v): u and v are the values that were compared, after the translation."""
    particles, linked = name in PARTICLE_TABLES, col in ID_COLUMNS or col in RELATIVES
    stored = same_bits(x[col], y[col])
    if stored and (m.trivial or not (particles or linked)):
        return "same", None, None
    u, v = val(x, col), val(y, col)
    if particles:
        rows = [p for p in val(x, "particle_id") if p not in m.only_ref]
        u = [q for p, q in zip(val(x, "particle_id"), u) if p not in m.only_ref]
        v = [q for p, q in zip(val(y, "particle_id"), v) if p not in m.only_cand]
    if linked:
        # The ids mean other particles in the two arms, so equal numbers prove nothing: compare after the translation.
        v = nested(v, m.conv)
        if equal(u, v):
            return ("same" if stored else "renumbered"), u, v
    elif particles and equal(u, v):
        return ("same" if stored else "subset"), u, v
    moved = False
    if col == "daughter_ids" and particles:
        moved = len(u) == len(v) and all(set().union(*[m.down(q) for q in a]) == set(b) and len(set(b)) == len(b) for a, b in zip(u, v))
    elif col in DEPOSITS:
        moved, m.merged = moved_deposits(x, y, m)
    elif col == "parent_ids":
        moved = len(u) == len(v) and all(sorted({m.up(q) for q in a}) == sorted(b) for a, b in zip(u, v))
    elif linked:
        moved = equal(nested(u, m.up), v)
    elif col == "truth_vertex_secondary":
        moved = len(u) == len(v) and all(0 <= a - b <= len(m.only_ref) for a, b in zip(u, v))
    if moved:
        return "moved", u, v
    if name == "particles" and len(u) == len(v):
        if col in END:
            return "stopped", u, v
        if col == "simulator_status" and all(p in m.touched for p, a, b in zip(rows, u, v) if a != b):
            return "stopped", u, v
    return "DIFFERENT", u, v


def chunk(A, B, lo, hi):
    """Events lo to hi-1 of every table."""
    maps, count, listed = {}, {}, []
    extra = {"ref": 0, "cand": 0, "events": 0, "end_differs": 0, "twins": 0, "ambiguous": 0, "twins_missing": 0, "merged_cells": 0}
    for x, y in zip(events(A["particles"], lo, hi), events(B["particles"], lo, hi)):
        m = maps[val(x, "event_id")] = Match(x, y)
        extra["ref"] += len(m.only_ref)
        extra["cand"] += len(m.only_cand)
        extra["events"] += bool(m.only_ref or m.only_cand)
        extra["end_differs"] += len(m.ended)
        extra["twins"] += m.twins
        extra["ambiguous"] += m.ambiguous
        extra["twins_missing"] += m.twins_missing
    for name in sorted(A):
        n = 0
        for x, y in zip(events(A[name], lo, hi), events(B[name], lo, hi)):
            e = val(x, "event_id")
            if e != val(y, "event_id") or e not in maps:
                raise Incomparable("table %s, row %d: other events" % (name, lo + n))
            n += 1
            for row, ids, arm in ((x, maps[e].ids[0], "reference"), (y, maps[e].ids[1], "candidate")):
                check_links(name, row, ids, arm)
            for col in x:
                if col == "event_id":
                    continue
                what, u, v = classify(name, col, x, y, maps[e])
                c = count.setdefault(name + "/" + col, {})
                c[what] = c.get(what, 0) + 1
                if what in ("DIFFERENT", "moved"):
                    size = lambda w: len(w) if isinstance(w, list) else 1
                    item = {"class": what, "table": name, "column": col, "event": e, "rows_ref": size(u), "rows_cand": size(v)}
                    if isinstance(u, list) and isinstance(v, list) and len(u) == len(v):
                        bad = [k for k in range(len(u)) if not equal(u[k], v[k])]
                        item.update(entries=len(bad), first=[{"row": k, "ref": str(u[k])[:200], "cand": str(v[k])[:200]} for k in bad[:3]])
                    listed.append(item)
        if n != hi - lo:
            raise Incomparable("table %s: %d of %d events from row %d" % (name, n, hi - lo, lo))
    extra["merged_cells"] = sum(m.merged for m in maps.values())
    return extra, count, listed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref")
    ap.add_argument("cand")
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--json")
    ap.add_argument("--show", type=int, default=100)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--tables", type=int, help="the number of tables that both arms have to hold")
    a = ap.parse_args()
    A, B = tables(a.ref), tables(a.cand)
    if a.tables is not None and len(A) != a.tables:
        raise Incomparable("%d tables, not %d" % (len(A), a.tables))
    if set(A) != set(B):
        raise Incomparable("the arms hold other tables: %s" % sorted(set(A) ^ set(B)))
    for name in A:
        a_, b_ = pq.read_schema(A[name]), pq.read_schema(B[name])
        if a_.names != b_.names or a_.types != b_.types:
            raise Incomparable("table %s: other columns or types" % name)
        if not a.events == pq.read_metadata(A[name]).num_rows == pq.read_metadata(B[name]).num_rows:
            raise Incomparable("table %s does not hold %d events in both arms" % (name, a.events))
    step = max(1, math.ceil(a.events / a.workers))
    parts = [(lo, min(lo + step, a.events)) for lo in range(0, a.events, step)]
    if a.workers > 1:
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(chunk, *zip(*[(A, B, lo, hi) for lo, hi in parts])))
    else:
        res = [chunk(A, B, lo, hi) for lo, hi in parts]
    extra, count, listed = {}, {}, []
    for e, c, l in res:
        for k, v in e.items():
            extra[k] = extra.get(k, 0) + v
        for col, d in c.items():
            for k, v in d.items():
                count.setdefault(col, {})[k] = count.get(col, {}).get(k, 0) + v
        listed += l
    bad = [x for x in listed if x["class"] == "DIFFERENT"]
    print("%d events; particles only in ref %d, only in cand %d, in %d events; particles with another end %d"
          % (a.events, extra["ref"], extra["cand"], extra["events"], extra["end_differs"]))
    print("groups of particles with the same birth in the reference: %d, of which the candidate lacks some: %d, all: %d; cells in which deposits became one entry: %d"
          % (extra["twins"], extra["ambiguous"], extra["twins_missing"], extra["merged_cells"]))
    print("%-45s" % "table/column" + "".join("%12s" % k for k in KINDS))
    for col, c in count.items():
        print("%-45s" % col + "".join("%12d" % c.get(k, 0) for k in KINDS))
    for item in bad[: a.show]:
        print("DIFFERENT", json.dumps(item))
    print("%d columns, the same in all events %d, %d column-events DIFFERENT" % (len(count), sum(1 for c in count.values() if set(c) == {"same"}), len(bad)))
    if a.json:
        json.dump({"events": a.events, "particles": extra, "columns": count, "listed": listed}, open(a.json, "w"), indent=1)
    return 1 if bad or extra["cand"] or not count else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Incomparable as err:
        print(err)
        sys.exit(2)
