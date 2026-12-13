import csv
import math
import statistics
from collections import Counter,defaultdict

sums=defaultdict(lambda:[[Counter() for _ in range(16)] for side in range(2)])
with open('photon.csv') as f:
    reader=csv.DictReader(f)
    keys=reader.fieldnames[7:]
    for row in reader:
        for band in ('all',row['band']):
            c=sums[row['process'],band][int(row['side'])][int(row['event'])]
            c.update({k:float(row[k]) for k in ['n','missing']+keys})
with open('summary.csv','x',newline='') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['process','band','metric','ref','model','difference_pct','two_se_pct'])
    n=missing=0
    for (proc,band),(cpu,model) in sorted(sums.items()):
        if band=='all':
            n+=sum(c['n'] for c in cpu)
            missing+=sum(c['missing'] for c in cpu)
        for k in keys:
            x=[c[k] for c in cpu]
            y=[c[k] for c in model]
            if sum(x)==sum(y)==0:
                continue
            delta=width=None
            if sum(x)>0:
                r=sum(y)/sum(x)
                delta=100*(r-1)
                width=200*statistics.stdev(b-r*a for a,b in zip(x,y))*math.sqrt(16)/sum(x)
            writer.writerow([proc,band,k,sum(x),sum(y),delta,width])
            if band=='all':
                print(proc,k,delta,width)
    print('interactions',int(n),'missing',int(missing))
    assert n+missing==11167829-2128
