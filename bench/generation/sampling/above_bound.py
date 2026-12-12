"""Share of today's official sample above its bound, from the recording of step 1 (all runs, all trial points).

    above_bound.py <pack dir> <out json>

Per channel and part: events whose point lies above its bound, and with F = |f| the shares
int F over points above the bound / int F (cross-section in such points) and int (F - bound)_+ / int F (excess), each
estimated as mean(g / bound) over the trial points. Channels are combined with their number of events, which is
proportional to their absolute cross-section.
"""
import glob, json, os, sys, tarfile
from collections import defaultdict
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from fit_bounds import read_bin

acc = defaultdict(lambda: np.zeros(6))   # (chan, vn): events, events above, sum F/M, sum F/M above, sum excess/M, trials
for t in sorted(glob.glob(os.path.join(sys.argv[1], "run_*", "g5rec.tar"))):
    with tarfile.open(t) as tf:
        for m in tf.getmembers():
            if not m.name.endswith("g5rec.bin"):
                continue
            parts = os.path.normpath(m.name).split("/")
            chan = parts[-3] + "/" + parts[-2].split("_")[0]
            _, _, r = read_bin(tf.extractfile(m).read())
            for vn in (1, 2):
                x = r[r["vn"] == vn]
                if not len(x):
                    continue
                q = x["f"] / x["bd"]; above = x["f"] > x["bd"]; a = x["acc"] == 1
                acc[(chan, vn)] += [a.sum(), (a & above).sum(), q.sum(), q[above].sum(), np.maximum(q - 1, 0).sum(), len(x)]
out = {}
for vn, name in ((1, "virtual"), (2, "non-virtual"), (0, "all")):
    ev = evab = xs = xsab = ex = 0.0
    for (chan, v), s in acc.items():
        if vn and v != vn:
            continue
        n, nab, sq, sqab, sex, _ = s
        if n == 0 or sq == 0:
            continue
        ev += n; evab += nab
        xs += n; xsab += n * sqab / sq; ex += n * sex / sq
    out[name] = {"events": int(ev), "events_above_bound": evab / ev, "xsec_in_points_above_bound": xsab / xs,
                 "excess": ex / xs}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(json.dumps(out, indent=1))
