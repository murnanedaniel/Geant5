"""Keep Geant4 generator events as the independent units."""
from collections import Counter,defaultdict
import csv
import math
from statistics import stdev

bins=defaultdict(lambda:[Counter() for _ in range(16)])
with open('choices.csv') as src:
    for row in csv.DictReader(src):
        values={k:float(row[k]) for k in ('observed','impossible','expected','variance','energy','weighted','interactions')}
        for group in [-1,int(row['band'])]:
            bins[group,int(row['process'])][int(row['event'])].update(values)
with open('summary.csv','x',newline='') as dst:
    w=csv.writer(dst,lineterminator='\n')
    w.writerow(['band','process','observed','expected','unsupported','delta_pct','two_se_pct','conditional_z','energy_pct','energy_two_se_pct'])
    for (group,code),data in sorted(bins.items()):
        total=sum(data,Counter())
        def delta(a,b):
            if not total[a]:
                return None,None
            ratio=total[b]/total[a]
            noise=stdev(d[b]-ratio*d[a] for d in data)*math.sqrt(len(data))
            return 100*(ratio-1),200*noise/total[a]
        z=(total['expected']-total['observed'])/math.sqrt(total['variance']) if total['variance'] else None
        w.writerow([group,code,int(total['observed']),total['expected'],int(total['impossible']),*delta('observed','expected'),z,*delta('energy','weighted')])
    observed=sum(sum(d['observed'] for d in data) for (group,code),data in bins.items() if group==-1)
    assert observed==sum(d['interactions'] for d in bins[-1,2012])
    print('interactions',int(observed))
