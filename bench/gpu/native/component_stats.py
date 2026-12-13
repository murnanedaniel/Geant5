"""Paired event means from the recorded development set, not the downstream verdict."""
from pathlib import Path
from collections import Counter
from statistics import mean,stdev
import csv
import math
import sys


def compare(a,b):
    if not sum(a):
        return mean(a),mean(b),None,None
    ratio=sum(b)/sum(a)
    se=stdev(y-ratio*x for x,y in zip(a,b))/math.sqrt(len(a))/mean(a)
    return mean(a),mean(b),100*(ratio-1),200*se


def photons(folder):
    data={(i,j):Counter() for i in range(16) for j in range(2)}
    for file in sorted(folder.glob('rows-*.csv')):
        for row in csv.DictReader(file.open()):
            key=int(row['event']),int(row['side'])
            c=data[key]
            c['count']+=int(row['count'])
            c['process_'+row['process']]+=int(row['count'])
            for name in ('steps','energy','path'):
                c[name]+=float(row[name])
    for i in range(16):
        assert data[i,0]['count']==data[i,1]['count']>0
    for name in sorted(set().union(*(c.keys() for c in data.values()))):
        if name=='count':
            continue
        yield ('gamma',name,*compare(*[[data[i,j][name] for i in range(16)] for j in (0,1)]))


def leptons(folder):
    samples={}
    for file in sorted(folder.glob('charged-*.csv')):
        for r in csv.DictReader(file.open()):
            if int(r['process'])==-99:
                continue
            event=int(r['event'])
            for name in ('all',r['medium']+'_'+r['pdg']+'_'+r['band']):
                a,b=samples.setdefault(name,([0.]*16,[0.]*16))
                a[event]+=float(r['cpu_path'])
                b[event]+=float(r['device_path'])
    for name,(a,b) in sorted(samples.items()):
        if sum(a)>0:
            yield ('charged',name,*compare(a,b))


if __name__=='__main__':
    g,e=map(Path,sys.argv[1:])
    writer=csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(('particle','metric','cpu_mean','gpu_mean','shift_pct','two_se_pct'))
    writer.writerows(photons(g))
    writer.writerows(leptons(e))
