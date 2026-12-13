"""Paired diagnostics on the step A validation events, one row per event and category."""
import math
from pathlib import Path
import sys

rows = {}
for f in Path(sys.argv[1]).glob('[0-9]*.txt'):
    for line in f.read_text().splitlines():
        row = list(map(float, line.split()))
        assert len(row) in (20,22)
        key = int(row[0]), int(row[1])
        assert key not in rows
        rows[key] = row
by_class = [[r for (event, k),r in rows.items() if k==kind] for kind in range(3)]
assert all(len(group)==112 for group in by_class)
means, zero, moving = by_class
totals = [[sum(col) for col in zip(*group)] for group in by_class]
w,z,m = totals
assert w[2]==14272554 and z[2]==987090 and z[2]+m[2]==44436333
print("zero",int(z[2]),"missed",int(z[9]),"ambiguous",int(z[8]),"destination checked",int(z[3]),"different",int(z[7]))
print("nonzero",int(m[2]),"additional zero",int(m[7]),"ambiguous",int(m[8]))
print("tungsten",int(w[2]),"next",int(w[3]),"same ion",int(w[4]),"same brem",int(w[5]))
print("saved path mismatches",int(w[6]),"sum absolute mm",w[-2],"maximum mm",max(r[-1] for r in means))
names = ['cpu','original','replay','ion','brems','both','prior_safety','reset_history','reuse_only','fresh_only']
for j,name in enumerate(names[:len(w)-12],10):
    ratio=w[j]/w[10]
    n=len(means)
    se=math.sqrt(n/(n-1)*sum((r[j]-ratio*r[10])**2 for r in means))/w[10]
    print(f"{name:16s} {w[j]/w[2]:.10g} mm  shift {100*(ratio-1):+.6f}%  se {100*se:.6f}%  vs replay {100*(w[j]-w[12])/w[10]:+.6f}%")
