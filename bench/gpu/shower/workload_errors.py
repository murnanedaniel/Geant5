"""Report sampling errors for the workload ratios. This does not change the 20% rule."""
import csv
import math
from pathlib import Path
import statistics
import sys
from disposition import load


def measure(folder,dest):
    cpu=load(folder/'profile.csv')
    hybrid=load(folder/'screen.csv')
    early=load(folder/'dispatch.csv')
    assert cpu.keys()==hybrid.keys()==early.keys() and len(cpu)==128
    with dest.open('x',newline='') as stream:
        out=csv.writer(stream,lineterminator='\n')
        out.writerow(['quantity','cpu_mean','hybrid_mean','shift_pct','two_se_pct'])
        for key in ('charged','photons','planes','sensitive','visible','deposit','secondary','before_drop'):
            x=[cpu[i]['secondary' if key=='before_drop' else key] for i in cpu]
            y=[hybrid[i]['secondary']+early[i]['dropped'] if key=='before_drop'
               else hybrid[i][key] for i in cpu]
            a,b=statistics.mean(x),statistics.mean(y)
            ratio=b/a
            residual=[t-ratio*r for r,t in zip(x,y)]
            se=statistics.stdev(residual)/(a*math.sqrt(len(cpu)))
            out.writerow([key,a,b,100*(ratio-1),200*se])


if __name__=='__main__':
    measure(Path(sys.argv[1]),Path(sys.argv[2]))
