"""Report changes as contributions to the total paired truth count shift."""
from collections import defaultdict
import csv
import math
from pathlib import Path
import statistics
import sys

groups=defaultdict(lambda:defaultdict(lambda:[0,0]))
for k in range(4):
    with (Path(sys.argv[1])/f'worker-{k}.csv').open() as f:
        for row in csv.DictReader(f):
            event=int(row['worker']),int(row['event'])
            for label in ('all','species birth momentum','species linked_pdg','species birth linked_pdg','species status linked_pdg'):
                name='total' if label=='all' else ' '.join(row[x] for x in label.split())
                counts=groups[label,name][event]
                for j,tag in enumerate(('cpu','gpu')):
                    counts[j]+=int(row[tag])
total=groups['all','total']
assert len(total)==128
writer=csv.writer(sys.stdout,lineterminator='\n')
writer.writerow(['partition','group','cpu','gpu','difference','pct_of_total','two_se_pct_of_total'])
for (label,name),rows in sorted(groups.items()):
    a,b=map(sum,zip(*rows.values()))
    base=[x for x,y in total.values()]
    ratio=(b-a)/sum(base)
    influence=[rows[i][1]-rows[i][0]-ratio*total[i][0] for i in total]
    se=statistics.stdev(influence)/(math.sqrt(len(base))*statistics.mean(base))
    writer.writerow([label,name,a,b,b-a,100*ratio,200*se])
