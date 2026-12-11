"""Are integration grid and virtual approximation of two process files the same? compare_grids.py <SubProcesses a> <SubProcesses b> <channel> ..."""
import math, sys
A, B = sys.argv[1], sys.argv[2]
chans = sys.argv[3:]
same = ave = 0; tot = []
for c in chans:
    def rd(d):
        X, M, V = [], [], []
        for l in open(d + "/" + c + "/mint_grids"):
            w = l.split()
            if w[0] == "AVE": X.append(w[1:])
            if w[0] == "MAX": M.append([float(x) for x in w[1:]])
            if w[0] == "SUM": S = [float(x) for x in w[1:6]]
            if w[0] == "SPE": P = w[1:]
        return X, M, S, P
    a, b = rd(A), rd(B)
    same += a[0][:33] == b[0][:33]; ave += a[0][33:] == b[0][33:]
    f = lambda M: math.prod(sum(m[k] for m in M[:-1]) / 32 for k in range(len(M[0])))
    tot.append((f(a[1]), f(b[1]), a[1][-1][0], b[1][-1][0], a[2][0], b[2][0], int(a[3][0]) * int(a[3][1]), int(b[3][0]) * int(b[3][1])))
print(len(chans), "channels, same integration grid", same, "same virtual approximation", ave)
s = [sum(t[i] for t in tot) for i in range(8)]
print("sum of mean bounds %.0f %.0f pb, virtual bounds %.0f %.0f, abs %.0f %.0f; points %g %g" % tuple(s))
