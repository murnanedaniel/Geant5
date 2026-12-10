#!/usr/bin/env python3
"""Processor-sharing model of a generation node: node-ms per event for other numbers of runs, from the recorded channel jobs of the 48 -O3 runs.

    gen_packing_model.py <run dir of job 62945517>

Assumption: cap full-speed threads of throughput at 128 busy threads and smt at 256. Four pairs are printed.
"""
import json,glob,tarfile,re,heapq,random,sys
O=sys.argv[1].rstrip('/')+'/'; runs=[]
for b in ('o3_n0','o3_n1','o3_n2'):
    for k in range(16):
        d='%s%s/run_%d/'%(O,b,k); r=json.load(open(d+'run.json')); J=[]
        with tarfile.open(d+'channel_logs.tgz') as t:
            for m in t:
                if m.name.endswith('log_MINT2.txt'):
                    x=t.extractfile(m).read().decode(errors='replace'); w=re.findall(r'Time in seconds:\s*(\d+)',x); c=re.findall(r'Time spent in Total\s*:\s*([-0-9.Ee+]+)',x)
                    if w and c: J.append((m.mtime-int(w[-1]),float(c[-1])))
        J.sort(); m=r['marks']; runs.append(([c for _,c in J],m['shower_start']-m['me_end'],m['run_complete']-m['shower_start'],r['events_out']))
def node(slots,cores,nrun,cap,smt,seed=0):
    """cap: throughput in full-speed threads at 128 busy threads, smt: the same at 256."""
    full=smt/256.0
    def rate(n): return 1.0 if n<=0 else (min(1.0,cap/ n) if n<=128 else (cap+(smt-cap)*(min(n,256)-128)/128.)/n)
    rnd=random.Random(seed); order=[rnd.randrange(48) for _ in range(nrun)] if nrun>48 else list(range(nrun))
    q=list(range(nrun)); ev=sum(runs[i][3] for i in order); v=0.0; t=0.0; H=[]; n=0; state={}; timers=[]; c=0
    def push(run,work,kind):
        nonlocal n,c; heapq.heappush(H,(v+work,c,run,kind)); c+=1; n+=1
    def start(slot,k): state[k]=dict(slot=slot,jobs=list(runs[order[k]][0][::-1]),left=0)
    def fill(k):
        s=state[k]
        while s['jobs'] and s['left']<cores: push(k,s['jobs'].pop()*full,'me'); s['left']+=1
    for s in range(min(slots,nrun)): start(s,q.pop(0))
    for k in list(state): fill(k)
    while H:
        w,_,k,kind=heapq.heappop(H); t+=(w-v)/rate(n); v=w; n-=1; s=state[k]
        if kind=='me':
            s['left']-=1
            if s['jobs']: fill(k)
            elif s['left']==0: push(k,runs[order[k]][1],'collect')     # serial parts ran on a nearly idle node
        elif kind=='collect': push(k,runs[order[k]][2],'shower')
        elif q: kk=q.pop(0); start(s['slot'],kk); fill(kk)
    return (t+20)*1000/ev,t
if __name__=='__main__':
    for cap,smt in ((100,110),(90,110),(110,110),(80,120)):
        print('model cap128 %d, 256 %d'%(cap,smt)); base=None
        for s,c,n in ((16,16,16),(16,16,32),(16,16,64),(18,16,18),(20,16,20),(20,16,40),(24,16,24),(24,16,48),(24,16,96),(32,8,32),(32,16,32),(32,16,64),(40,8,40)):
            x,t=node(s,c,n,cap,smt); base=base or x; print('   %2d slots x %2d cores, %2d runs: %.2f node-ms, %5.0f s, %+.1f%%'%(s,c,n,x,t,100*(x/base-1)))
