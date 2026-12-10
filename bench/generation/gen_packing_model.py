#!/usr/bin/env python3
"""Processor-sharing model of a generation node: node-ms per event for other numbers of runs, from the recorded channel jobs of the 48 -O3 runs.

    gen_packing_model.py <run dir of job 62945517>

Assumptions: the throughput of the node is cap full-speed threads at 128 busy threads and smt at 256 (four pairs are printed), the
recorded CPU of a channel job was taken on a full node, collection and shower are one thread each, and a pack has 20 s of overhead.
Every layout is averaged over 24 starting points in the list of the 48 runs, so all layouts see the same work.
"""
import json,tarfile,re,heapq,sys
O=sys.argv[1].rstrip('/')+'/'; runs=[]
for b in ('o3_n0','o3_n1','o3_n2'):
    for k in range(16):
        d='%s%s/run_%d/'%(O,b,k); r=json.load(open(d+'run.json')); J=[]
        with tarfile.open(d+'channel_logs.tgz') as t:
            g=lambda f: sorted(m.name.rsplit('/',1)[0] for m in t if m.name.endswith(f)); logs=g('log_MINT2.txt')
            if not logs or len(set(logs))!=len(logs) or logs!=g('/nevts'): sys.exit('channel without a log, or twice, in '+d)   # nevts: the events asked of a channel job
            n=max(int(x) for x in re.findall(r'Completed:\s*(\d+)',open(d+'mg.log',errors='replace').read()))
            assert len(logs)==n, '%d channel logs, MadGraph ran %d jobs in %s'%(len(logs),n,d)
            assert r['events_out']>0 and r['rc']==0, d
            for m in t:
                if m.name.endswith('log_MINT2.txt'):
                    x=t.extractfile(m).read().decode(errors='replace'); w=re.findall(r'Time in seconds:\s*(\d+)',x); c=re.findall(r'Time spent in Total\s*:\s*([-0-9.Ee+]+)',x)
                    if not w or not c: sys.exit('no time in %s of %s'%(m.name,d))
                    J.append((m.mtime-int(w[-1]),float(c[-1])))
        assert 0.98*(r['time_v']['user_s']+r['time_v']['sys_s']) < sum(c for _,c in J), 'channel jobs missing in '+d   # their timers hold 99.5% of the CPU of a run
        J.sort(); m=r['marks']; assert m['me_start']<m['me_end']<m['shower_start']<m['run_complete'] and min(c for _,c in J)>=0, d
        runs.append(([c for _,c in J],m['shower_start']-m['me_end'],m['run_complete']-m['shower_start'],r['events_out']))
def state_left(state): return [k for k in state if state[k]['jobs'] or state[k]['left']]
def node(slots,cores,nrun,cap,smt,first=0):
    """cap: throughput in full-speed threads at 128 busy threads, smt: the same at 256."""
    full=smt/256.0
    def rate(n): return 1.0 if n<=0 else (min(1.0,cap/ n) if n<=128 else (cap+(smt-cap)*(min(n,256)-128)/128.)/n)
    order=[(first+i)%48 for i in range(nrun)]
    done=0; q=list(range(nrun)); ev=sum(runs[i][3] for i in order); v=0.0; t=0.0; H=[]; n=0; state={}; timers=[]; c=0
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
        else:
            done+=1
            if q: kk=q.pop(0); start(s['slot'],kk); fill(kk)
    assert done==nrun and not state_left(state), 'unfinished runs'
    return (t+20)*1000/ev,t
if __name__=='__main__':
    for cap,smt in ((100,110),(90,110),(110,110),(80,120)):
        print('cap128 %d, 256 %d (one thread of a full node: %.2f of its speed alone)'%(cap,smt,smt/256)); base=None
        for s,c in ((16,16),(18,16),(20,16),(24,16),(32,8),(32,16)):
            # waves that start at traces 0, 16, 32 and so on use every one of the 48 runs equally often
            r=[node(s,c,s,cap,smt,f) for f in range(0,48,2)]; x=sum(a for a,_ in r)/len(r); base=base or x
            print('   %2d runs x %2d cores: %.2f node-ms, wave %5.0f s, %+.1f%%'%(s,c,x,sum(b for _,b in r)/len(r),100*(x/base-1)))
