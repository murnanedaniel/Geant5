#!/usr/bin/env python3
"""Events of two builds with the same seeds, run by run: parton events in the LHE files, summaries after merging, cross-section.

    gen_pair_builds.py <run dir of the job> <summary dir of the job> <out json>      packs ninja_n*, o3_n*, o3znver3_n* (o3.plan)

Parton events: equal as printed, equal at the same place in the file at five digits, and shared by the two files at five
digits. Merged events: summary rows equal at four digits. The shower draws from one random sequence per run, so after the
first difference the remaining merged events of a run are new showers.
"""
import collections,json,re,glob,gzip,math,sys,numpy as np,pandas as pd
from concurrent.futures import ProcessPoolExecutor
O, F = sys.argv[1] + '/', sys.argv[2] + '/'
def lhe(f):
    ev=[];cur=None
    for l in gzip.open(f,'rt'):
        t=l.strip()
        if t.startswith('<event') and not t.startswith('<eventgroup'): cur=[]
        elif cur is not None:
            if len(cur)>0 and len(cur)==1+int(cur[0][0]): ev.append(cur); cur=None
            else: cur.append(t.split())
    return ev
def key(e,d):
    return tuple(tuple(x[:6]+['%.*e'%(d-1,float(v)) for v in x[6:11]]) for x in e[1:])+('%.*e'%(d-1,float(e[0][2])),)
def near(x,y,tol):  # same records and every momentum within tol of the largest energy of the event
    if len(x)!=len(y) or [a[:6] for a in x[1:]]!=[b[:6] for b in y[1:]]: return False
    m=tol*max(float(a[9]) for a in x[1:]); return all(abs(float(u)-float(v))<=m for a,b in zip(x[1:],y[1:]) for u,v in zip(a[6:11],b[6:11]))
def one(a):
    b,n,k=a; A,B=[lhe(O+'%s_n%d/run_%d/events.lhe.gz'%(x,n,k)) for x in ('ninja',b)]
    raw=sum(x==y for x,y in zip(*[re.findall(r'<event[ >].*?</event>',gzip.open(O+'%s_n%d/run_%d/events.lhe.gz'%(x,n,k),'rt').read(),re.S) for x in ('ninja',b)]))
    same=sum(x==y for x,y in zip(A,B)); nr=sum(near(x,y,1e-5) for x,y in zip(A,B)); bad=[i for i,(x,y) in enumerate(zip(A,B)) if not near(x,y,1e-5)]; ka=[key(x,5) for x in A]; kb=[key(x,5) for x in B]
    pos=sum(x==y for x,y in zip(ka,kb)); shared=sum((collections.Counter(ka)&collections.Counter(kb)).values()); first=next((i for i,(x,y) in enumerate(zip(ka,kb)) if x!=y),-1)
    P,Q=[pd.read_parquet(F+'%s_n%d/run_%d.parquet'%(x,n,k)) for x in ('ninja',b)]
    P=P.drop(columns=[c for c in P if 'run' in c]);Q=Q[P.columns]
    r=lambda D:[tuple('%.4g'%v for v in x) for x in D.to_numpy(float)]
    p,q=r(P),r(Q); s=sum((collections.Counter(p)&collections.Counter(q)).values()); m=min(len(p),len(q)); fd=next((i for i in range(m) if p[i]!=q[i]),-1)
    J=[json.load(open(O+'%s_n%d/run_%d/run.json'%(x,n,k))) for x in ('ninja',b)]
    return dict(b=b,n=n,k=k,lhe=(len(A),len(B)),same=same,pos5=pos,shared5=shared,first=first,raw=raw,near=nr,bad=len(bad),firstbad=bad[0] if bad else -1,out=(len(p),len(q)),shared_out=s,first_out=fd,xs=[j['fxfx_xs_pb_as_printed'][0] for j in J])
if __name__=='__main__':
    with ProcessPoolExecutor(12) as ex: R=list(ex.map(one,[(b,n,k) for b in ('o3','o3znver3') for n in range(3) for k in range(16)]))
    json.dump(R,open(sys.argv[3],'w'))
    for b in ('o3','o3znver3'):
        r=[x for x in R if x['b']==b]; S=lambda f:sum(f(x) for x in r)
        print(b,'parton',S(lambda x:x['lhe'][0]),S(lambda x:x['lhe'][1]),'whole block as printed',S(lambda x:x['raw']),'particles as printed',S(lambda x:x['same']),'same place 5 digits',S(lambda x:x['pos5']),'same place within 1e-5',S(lambda x:x['near']),'shared 5 digits',S(lambda x:x['shared5']),'runs fully equal',S(lambda x:x['pos5']==x['lhe'][0]==x['lhe'][1]))
        print('  merged',S(lambda x:x['out'][0]),S(lambda x:x['out'][1]),'shared rows',S(lambda x:x['shared_out']),'runs with equal rows',S(lambda x:x['first_out']<0 and x['out'][0]==x['out'][1]))
        d=np.array([x['xs'][1]/x['xs'][0]-1 for x in r]); print('  xs paired %.3f%% +- %.3f%%'%(100*d.mean(),100*d.std(ddof=1)/math.sqrt(len(d))),'runs changed',int((d!=0).sum()))
        for x in r:
            if b!='o3' and x['bad']: print('   ',{q:x[q] for q in ('n','k','pos5','near','firstbad','shared5','first_out','out')})
