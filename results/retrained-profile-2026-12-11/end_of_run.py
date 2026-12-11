import json,glob
import numpy as np
H='/pscratch/sd/d/danieltm/geant5_wp2/retrain/'
def load(d,t):
    X=[];S=[];E=[];K=[]
    for f in sorted(glob.glob(H+d+'/workers_'+t+'/*.json')):
        ev=json.load(open(f))['events']; n=len(ev); x=np.zeros(n); p=np.zeros(n); start=np.zeros(n); end=np.zeros(n); last={}
        for e in ev:   # in order of their end
            s=last.get(e['thread'],0.); start[e['event']]=s; last[e['thread']]=s+e['cycle_wall_s']; end[e['event']]=last[e['thread']]
            x[e['event']]=e['cycle_cpu_s']; p[e['event']]=e['primaries']
        X.append(x);S.append(start);E.append(sorted(last.values()));K.append(p)
    return np.array(X),np.array(S),np.array(E),np.array(K)
for d,a,b in (('63013933','1_base_1024','5_base_2048'),('63013934','6_base_1024','2_base_2048')):
    x1,s1,e1,k1=load(d,a); x2,s2,e2,k2=load(d,b)
    print(d,'same primaries per event in both copies:',bool((k2[:,:1024]==k2[:,1024:]).all()),' 1024 pool as first copy:',bool((k1==k2[:,:1024]).all()))
    for lo in (768,832,896,928,960,992):
        s=slice(lo,lo+32)
        print('  events %d-%d: CPU 2nd copy/1st copy %.3f | 1,024 pool / 1st copy of 2,048 pool %.3f'%(lo,lo+31,x2[:,1024:][:,s].sum()/x2[:,:1024][:,s].sum(), x1[:,s].sum()/x2[:,:1024][:,s].sum()))
    for nm,e in (('1024',e1),('2048',e2)): print('  thread ends in pool',nm,'s before the last thread: mean %.0f, quartiles'%(e[:,-1:]-e).mean(), [round(float(v)) for v in np.percentile(e[:,-1:]-e,(25,50,75,100))])
    # events after which order
    i=np.argsort(-x2[:,:1024].mean(0))[:8]; print('  most expensive events',[(int(j),round(float(x2[:,j].mean()),0)) for j in i])
    print('  mean start time of events 1790-1800 and 2040-2047 in 2048 pool', s2[:,1790:1800].mean().round(), s2[:,2040:].mean().round(), 'loop end',e2[:,-1].mean().round())
