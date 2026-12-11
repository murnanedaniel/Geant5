"""Signs of the merged events by type (S, H) and parton multiplicity: each merged event is matched to its parton event.

    gen_sh_merged.py <node dir with run_*/events.lhe.gz and run_*/events_0.hepmc.gz> [run number ...]

The key is the momentum of the top quark of the hard process and the sign of the weight. The closest parton event is taken, and each parton
event at most once. The last line has the counts per run, the events without a partner, the events whose partner was taken already, and
those with a second candidate of another type or multiplicity.
"""
import collections
import glob
import gzip
import json
import multiprocessing
import os
import re
import sys


def one(d):
    res = collections.Counter()
    miss = T = amb = twice = 0
    used = set()
    idx = collections.defaultdict(list)
    n = 0
    it = gzip.open(d + '/events.lhe.gz', 'rt')
    for l in it:
        if l.lstrip().startswith('<event') and 'eventgroup' not in l:
            a = dict(re.findall(r"(\w+)\s*=\s*['\"]\s*(-?\d+)", l))
            h = next(it).split()
            fin, tp = 0, None
            for _ in range(int(h[0])):
                p = next(it).split()
                if p[1] == '1':
                    if p[0] == '6':
                        tp = (float(p[6]), float(p[7]), float(p[8]))
                    elif p[0] != '-6':
                        fin += 1
            idx[(round(tp[0], 2), round(tp[1], 2))].append((tp, int(a['npNLO']), fin, float(h[2]) < 0, n))
            n += 1

    def partner(cand, w):
        hits = {}
        for c in cand:
            for dx in (-.01, 0, .01):
                for dy in (-.01, 0, .01):
                    for e in idx.get((round(c[0] + dx, 2), round(c[1] + dy, 2)), ()):
                        if abs(e[0][2] - c[2]) < 1e-2 * max(1, abs(c[2])) and e[3] == (w < 0):
                            r = sum((x - y) ** 2 for x, y in zip(e[0], c))
                            if e[4] not in hits or r < hits[e[4]][0]:
                                hits[e[4]] = (r, e)
        return [e for r, e in sorted(hits.values(), key=lambda h: h[0])]

    def close(cand, w):
        nonlocal amb, twice
        hits = partner(cand, w)
        if not hits:
            return 1
        amb += any(h[1:3] != hits[0][1:3] for h in hits)
        hit = next((h for h in hits if h[4] not in used), None)
        if hit is None:
            twice += 1
            return 0
        used.add(hit[4])
        res[hit[1:4]] += 1
        return 0

    cand, w = [], None
    for l in gzip.open(d + '/events_0.hepmc.gz', 'rt'):
        if l[:2] == 'E ':
            if w is not None:
                T, miss = T + 1, miss + close(cand, w)
            cand, w = [], float(l.split()[13])
        elif l[:2] == 'P ' and len(cand) < 3:
            p = l.split()
            if p[2] == '6':
                cand.append((float(p[3]), float(p[4]), float(p[5])))
    if w is not None:
        T, miss = T + 1, miss + close(cand, w)
    return os.path.basename(d)[4:], res, T, miss, twice, amb


def table(res):
    return [[k[0], "S" if k[0] == k[1] else "H", int(k[2]), v] for k, v in sorted(res.items())]


runs = [sys.argv[1] + '/run_' + k for k in sys.argv[2:]] or sorted(glob.glob(sys.argv[1] + '/run_*'))
res, T, miss, twice, amb, per_run = collections.Counter(), 0, 0, 0, 0, {}
with multiprocessing.Pool(int(os.environ.get("G5_CHECK_JOBS", 16))) as pool:
    for k, r, t, m, u, a in pool.imap_unordered(one, runs):
        res.update(r)
        T, miss, twice, amb = T + t, miss + m, twice + u, amb + a
        per_run[k] = table(r)
print('merged events', T, 'without a partner', miss, 'partner taken already', twice, 'ambiguous type', amb)
N=sum(res.values()); S=sum(v for k,v in res.items() if k[2] and k[0]==k[1])/N; H=sum(v for k,v in res.items() if k[2] and k[0]!=k[1])/N
for k in sorted({k[:2] for k in res}):
    a,b=res[k+(False,)],res[k+(True,)]; print('npNLO',k[0],'partons',k[1],'S' if k[0]==k[1] else 'H','share %.4f neg/type %.4f neg/all %.4f'%((a+b)/N,b/(a+b),b/N))
print('f %.4f  neg S %.4f  neg H %.4f  floor %.4f'%(S+H,S,H,H/(1-2*S)))

print(json.dumps({"merged": T, "without_partner": miss, "partner_taken": twice, "ambiguous": amb, "counts": table(res), "counts_per_run": per_run}))
