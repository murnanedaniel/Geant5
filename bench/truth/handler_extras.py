#!/usr/bin/env python3
"""One line for every particle of a truncated record that the stock record does not have.

    handler_extras.py <stock pool> <handler pool>      (in the image)

Shows where the particle was born and ended, its momentum at birth, its parent, the stock particles born at the same
vertex, and which hit collections link to it. Pools as for handler_check.py.
"""
import collections
import concurrent.futures
import glob
import os
import sys
import warnings

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handler_check as H  # noqa: E402

warnings.filterwarnings("ignore")


def one(w):
    a, b = (H.load(os.path.join(p, w, "edm4hep.root")) for p in sys.argv[1:3])
    out, seen, at = [], set(), {}
    for i in range(len(b["n"])):
        at.setdefault(int(b["n"][i][0]), i)
    for e in range(len(a["n"])):
        ev = int(a["n"][e][0])
        if ev in seen:
            continue
        seen.add(ev)
        g = at[ev]
        ka, kb = H.key(a, e).tolist(), H.key(b, g).tolist()
        stock = set(ka)
        for j, k in enumerate(kb):
            if k in stock:
                continue
            s = "%s ev %d pdg %d gen %d r %.1f z %.1f p %s end r %.1f z %.1f" % (
                w, ev, k[0], b["generatorStatus"][g][j], np.hypot(k[1], k[2]), k[3],
                tuple(round(float(x), 5) for x in k[4:7]),
                np.hypot(b["endpoint.x"][g][j], b["endpoint.y"][g][j]), b["endpoint.z"][g][j])
            if b["parents_end"][g][j] > b["parents_begin"][g][j]:
                q = kb[int(b["parents"][g][b["parents_begin"][g][j]])]
                s += " | parent pdg %d r %.1f z %.1f in stock %s" % (q[0], np.hypot(q[1], q[2]), q[3], q in stock)
            s += " | stock at same vertex: " + str(
                [(q[0], round(float(np.linalg.norm(q[4:7])), 5)) for q in ka if q[1:4] == k[1:4]][:5])
            n = {c: int((b[c][g] == j).sum()) for c in H.INNER + H.OTHER}
            out.append(s + " | links " + str({c: v for c, v in n.items() if v}))
    return out


if __name__ == "__main__":
    ws = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(sys.argv[1], "*", "edm4hep.root")))
    with concurrent.futures.ProcessPoolExecutor(8) as ex:
        for lines in ex.map(one, ws):
            print("\n".join(lines), end="\n" if lines else "")
