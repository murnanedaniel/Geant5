"""Screen of job_fac.sh: per layout the trace of step iterations, host time in hits and in the wait, kernel times, steps per action."""
import sys, glob, json, os, collections, numpy as np
R=sys.argv[1]
for l in open(R+'/marks.txt'):
    t,k,_=l.split()
    if k!='end': continue
    K={'K32':32,'K8':8}.get(t.split('_')[2] if t.count('_')>1 else '',1); bj=[json.load(open(f)) for f in glob.glob(f'{R}/{t}/p?.json')+glob.glob(f'{R}/{t}/p??.json')]
    n=K*sum(b['n_events'] for b in bj); tr=[np.fromfile(f).reshape(-1,8) for f in glob.glob(f'{R}/{t}/p*.f64')]
    if not tr: print(t,'no trace'); continue
    A=np.concatenate(tr); st=A[:,5].sum()
    print(f'\n== {t}: events {n}, steps/event {st/n/1e6:.2f}M, iterations/stream {len(A)/len(tr):.0f}, mean active {A[:,5].mean():.0f}')
    print('   CPU-s/event: hits %.3f wait %.3f process %.3f | wall-s/event: hits %.3f wait %.3f'%(A[:,2].sum()/n,A[:,4].sum()/n,sum(b['event_loop_process_cpu_s'] for b in bj)/n,A[:,1].sum()/n,A[:,3].sum()/n))
    d=np.concatenate([np.diff(a[:,0]) for a in tr]); N=np.concatenate([a[1:,5] for a in tr]); q=d<np.percentile(d,99.5)
    X=np.c_[np.ones(q.sum()),N[q]]; c=np.linalg.lstsq(X,d[q],rcond=None)[0]
    print('   iteration time = %.0f us + %.2f ns x active'%(c[0]*1e6,c[1]*1e9))
    for a,b in ((0,1e3),(1e3,1e4),(1e4,1e5),(1e5,1e7)):
        m=(N>=a)&(N<b)&q
        if m.any(): print('   active %7d-%-8d: %5.1f%% of time, %5.1f%% of steps, %6.2f ns/step'%(a,b,100*d[m].sum()/d[q].sum(),100*N[m].sum()/N[q].sum(),1e9*d[m].sum()/max(1,N[m].sum())))
    T=collections.Counter(); D=None
    for f in glob.glob(f'{R}/{t}/*.celer.json'):
        r=json.load(open(f)); lab=r['internal']['actions']['label']; r=r['result']
        for a in r['time'].get('actions') or []:
            for k,v in (a or {}).items(): T[k]+=v
        if 'action-diagnostic' in r: x=np.array(r['action-diagnostic']['actions'],float); D=x if D is None else D+x
    if T: s=sum(T.values()); print('   kernels: %.1f GPU-ms/event = %.1f node-ms |'%(1e3*s/n,250*s/n),', '.join('%s %.1f'%(k,1e3*v/n) for k,v in T.most_common(20)))
    if D is not None:
        for p,g in ((0,'gamma'),(2,'e-'),(3,'e+')): print('   steps/event M',g,', '.join('%s %.3f'%(lab[i],D[p,i]/n/1e6) for i in np.argsort(-D[p])[:9] if D[p,i]))
