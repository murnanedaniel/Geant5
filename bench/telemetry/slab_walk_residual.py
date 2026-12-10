#!/usr/bin/env python3
"""Is the end of every flight where its own start says it must be? Stock against another arm, without a control.

  slab_walk_residual.py <dir> --events 8 9 ... --arm walk|nudge|nudge-flight [--json out.json]

Reads <dir>/off_<i>/ and <dir>/<arm>_<i>/ from --slab-walk-log up to the first point with another track, volume or engine
state. A flight runs from one logged point of a track to the next. With the difference of the arms at its start (position
dx, direction du), the end has to differ by

    dx + L du + u dL      dL = (A dx + B du) / sigma      for an interaction: the same number of interaction lengths
                          dL = -(n dx + L n du) / (n u)   for a track that ends on a surface

A, B, sigma and n are logged by the stock arm. The residual is the difference between this and the logged end. Rounding
allows about  eps * sqrt(steps) * (|x| (1 + |A| / sigma) + L + 3 / sigma), and the energy difference dE of the arms moves the
end along the flight by at most 4 L dE/E (no photon or neutron cross section here is asked to change faster than E^4; the
resonances of a neutron can, so neutrons are listed apart). The prediction is linear: a surface bent with a radius of 1 mm
or more adds at most (dx + L du)^2 / 1 mm times 1 + |A| / sigma. CANDIDATE: a residual above 100 times the sum of the three.
At the outside of the world Geant4 has no normal: the face of the box is taken from the end point.

Also counted: flights by decade of the start difference in position and in direction, and for each of these classes those
that end more than 100 times further apart than they started and than rounding allows ("jumps"), so that arms can be
compared at equal start difference.
"""
import argparse
import json
import math
import os
import sys
from collections import Counter
from multiprocessing import Pool

EPS = 2.220446049250313e-16


def vec(u, i):
    return float(u[i]), float(u[i + 1]), float(u[i + 2])


def sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(dot(a, a))


def decade(d):
    return "0" if d == 0 else str(max(-16, math.floor(math.log10(d))))


def event(job):
    d, arm, i = job
    out = {"event": i}
    for p in ("gamma", "neutron"):
        r = {"flights": 0, "checked": 0, "unchecked": Counter(), "by_start": Counter(), "jumps": [], "jump_decade": Counter(), "flights_2d": Counter(), "jumps_2d": Counter(),
             "ratio": Counter(), "finds": Counter(), "candidates": 0, "top": [], "identical_start": {"flights": 0, "largest_mm": 0.0, "row": None}}
        with open(os.path.join(d, "off_%d" % i, p + "_0.txt")) as f, open(os.path.join(d, "%s_%d" % (arm, i), p + "_0.txt")) as g:
            for x, y in zip(f, g):
                a, b = x.split(), y.split()
                if len(a) != 36 or len(b) != 36 or a[:4] != b[:4] or a[9] != b[9]:
                    break
                r["flights"] += 1
                x1, x0, u = vec(a, 4), vec(a, 10), vec(a, 13)
                dend, dx, du = sub(vec(b, 4), x1), sub(vec(b, 10), x0), sub(vec(b, 13), u)
                e0 = float(a[16])
                de = abs(float(b[16]) - e0) / e0 if e0 > 0 else 0.0
                steps, surface, good = int(a[18]), a[20] == "1" or a[2] == "Transportation", a[21] == "1"
                s, e = norm(dx), norm(dend)
                key = decade(s)
                r["by_start"][key] += 1
                L = dot(sub(x1, x0), u)
                sigma, A, B, n = float(a[22]), vec(a, 23), vec(a, 26), vec(a, 29)
                row = None
                if a[20] == "0" and a[2] == "Transportation":   # left the world
                    k = max((k for k in range(3) if abs(dend[k]) < 1e-9), key=lambda k: abs(x1[k]), default=None)
                    good = k is not None
                    n = tuple(1.0 if j == k else 0.0 for j in range(3))
                nu = dot(n, u)
                if surface and good and abs(nu) > 1e-9:
                    dl, extra = -(dot(n, dx) + L * dot(n, du)) / nu, 1 / abs(nu)
                    near = 0.0
                elif not surface and good and sigma > 0:
                    dl, extra = (dot(A, dx) + dot(B, du)) / sigma, 1 + norm(A) / sigma
                    near = 3 / sigma
                else:
                    r["unchecked"]["surface" if surface else "normal" if sigma > 0 else "no cross section"] += 1
                    dl = None
                if dl is not None:
                    r["checked"] += 1
                    res = norm(tuple(dend[k] - dx[k] - L * du[k] - dl * u[k] for k in range(3)))
                    size = norm(x0) + L
                    tol = EPS * math.sqrt(steps) * (size * extra + L + near) + 4 * L * de
                    rounding = tol - 4 * L * de
                    tol += (s + L * norm(du)) ** 2 * extra
                    q = res / tol
                    r["finds"][decade(100 * tol)] += 1
                    r["ratio"]["<1" if q < 1 else "<10" if q < 10 else "<100" if q < 100 else "<1000" if q < 1000 else ">=1000"] += 1
                    row = {"event": i, "particle": p, "track": int(a[1]), "process": a[2], "volume": a[17], "residual_mm": res, "allowed_mm": tol,
                           "ratio": q, "start_mm": s, "start_dir": norm(du), "start_de": de, "end_mm": e, "explained_mm": norm(tuple(dx[k] + L * du[k] + dl * u[k] for k in range(3))),
                           "length_mm": L, "mfp_mm": 1 / sigma if sigma > 0 else None, "stock_steps": steps, "planes": int(b[19]), "walk_steps": int(b[18]),
                           "min_step_mm": min(float(a[32]), float(b[32])), "min_side_mm": float(b[33]), "end_to_plane_mm": float(a[34]), "end_to_side_mm": float(a[35])}
                    if q > 100:
                        r["candidates"] += 1
                    r["top"].append(row)
                    if len(r["top"]) > 400:
                        r["top"] = sorted(r["top"], key=lambda t: -t["ratio"])[:20]
                key2 = key + "," + decade(norm(du))
                r["flights_2d"][key2] += 1
                if s > 0 and e > 100 * max(s, rounding if dl is not None else 1e-9):
                    r["jump_decade"][key] += 1
                    r["jumps_2d"][key2] += 1
                if e > 1e-7 and s < 1e-9:
                    r["jumps"].append(row or {"event": i, "particle": p, "process": a[2], "start_mm": s, "end_mm": e, "unchecked": True})
                if s == 0 and e > 0:
                    z = r["identical_start"]
                    z["flights"] += 1
                    if e > z["largest_mm"]:
                        z["largest_mm"], z["row"] = e, row
        r["top"] = sorted(r["top"], key=lambda t: -t["ratio"])[:20]
        out[p] = r
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--events", type=int, nargs="+", required=True)
    ap.add_argument("--arm", default="walk")
    ap.add_argument("--json")
    ap.add_argument("--processes", type=int, default=2)
    a = ap.parse_args()
    with Pool(a.processes) as pool:
        rows = pool.map(event, [(a.dir, a.arm, i) for i in a.events], chunksize=1)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=1)
    cand = 0
    for p in ("gamma", "neutron"):
        tot, start, jump, un = Counter(), Counter(), Counter(), Counter()
        for r in rows:
            tot.update(r[p]["ratio"]); start.update(r[p]["by_start"]); jump.update(r[p]["jump_decade"]); un.update(r[p]["unchecked"])
        c = sum(r[p]["candidates"] for r in rows)
        finds = Counter()
        for r in rows:
            finds.update(r[p]["finds"])
        cand += c
        print("%s %s: flights %d, checked %d, not checked %s, residual over allowed %s, candidates %d" % (
            a.arm, p, sum(r[p]["flights"] for r in rows), sum(r[p]["checked"] for r in rows), dict(un), dict(tot), c))
        print("   start difference (decade: flights, jumps)", ", ".join("%s: %d, %d" % (k, start[k], jump[k]) for k in sorted(start, key=lambda k: -99 if k == "0" else int(k))))
        print("   size of an error that would be a candidate (decade in mm: flights)", ", ".join("%s: %d" % (k, finds[k]) for k in sorted(finds, key=int)))
        z = max((r[p]["identical_start"] for r in rows), key=lambda t: t["largest_mm"])
        print("   identical start position, other end: %d flights, largest %.2g mm: %s" % (sum(r[p]["identical_start"]["flights"] for r in rows), z["largest_mm"], json.dumps(z["row"])))
        js = [j for r in rows for j in r[p]["jumps"]]
        chk = [j for j in js if not j.get("unchecked")]
        if js:
            q = sorted(j["ratio"] for j in chk) or [0]
            print("   flights from below 1e-9 to above 1e-7 mm: %d, checked %d, residual over allowed: median %.2g, largest %.2g; largest residual %.2g mm" % (
                len(js), len(chk), q[len(q) // 2], q[-1], max([j["residual_mm"] for j in chk] or [0])))
    top = sorted((t for r in rows for p in ("gamma", "neutron") for t in r[p]["top"]), key=lambda t: -t["ratio"])[:20]
    keys = ["event", "particle", "track", "process", "volume", "residual_mm", "allowed_mm", "ratio", "start_mm", "start_dir", "start_de", "end_mm", "length_mm", "mfp_mm",
            "stock_steps", "planes", "min_step_mm", "min_side_mm", "end_to_plane_mm", "end_to_side_mm"]
    print("largest 20 by ratio:\n" + " ".join(keys))
    for t in top:
        print(" ".join("%.3g" % t[k] if isinstance(t[k], float) else str(t[k]) for k in keys))
    print("CANDIDATES %d" % cand)
    return 1 if cand else 0


if __name__ == "__main__":
    sys.exit(main())
