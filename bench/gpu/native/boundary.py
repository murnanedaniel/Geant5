import csv
import math
import statistics

with open('boundary.csv') as f:
    rows=list(csv.DictReader(f))
assert len(rows)==len(set(r['event'] for r in rows))==112
for k in ('input','tungsten','w_host','zero','z_host','compared','wrong','changed','reused'):
    n=sum(int(r[k]) for r in rows)
    print(k,n)
    if k in ['input','tungsten','zero','wrong','changed']:
        assert n==dict(input=287650722,tungsten=14272554,zero=987090,wrong=0,changed=0)[k]
x=[float(r['truth']) for r in rows]
for tag in ['live','reset']:
    y=[statistics.mean(float(r[tag+str(j)]) for j in range(4)) for r in rows]
    ratio=sum(y)/sum(x)
    se=statistics.stdev(b-ratio*a for a,b in zip(x,y))/math.sqrt(len(rows))/statistics.mean(x)
    print(tag,'percent',100*(ratio-1),'two se',200*se)
