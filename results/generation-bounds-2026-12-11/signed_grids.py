"""Signed cross-section per multiplicity of the second grid step (column 2 of SUM): signed_grids.py <channel list> <SubProcesses> ..."""
import math, sys
nj = lambda c: len(c.split("/")[0].split("_")[-1].replace("ttx", "").replace("x", ""))
C = open(sys.argv[1]).read().split(); acc = {k: [0, 0] for k in (0, 1, 2)}
for d in sys.argv[2:]:
    T = {k: [0, 0] for k in acc}
    for c in C:
        for l in open(d + "/" + c + "/mint_grids"):
            w = l.split()
            if w[0] == "SUM": T[nj(c)][0] += float(w[2])
            if w[0] == "QSM": T[nj(c)][1] += float(w[2]) ** 2
    print(d[:8], " ".join("%d: %.1f +- %.1f" % (k, v, math.sqrt(e)) for k, (v, e) in T.items()))
    for k, (v, e) in T.items(): acc[k][0] += v / e; acc[k][1] += 1 / e
print("mean", " ".join("%d: %.1f +- %.1f" % (k, v / e, e ** -.5) for k, (v, e) in acc.items()))
