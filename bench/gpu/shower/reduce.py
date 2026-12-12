"""Reduce per-event workload and warm pool timing to auditable rows."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
from statistics import median
import sys


def fields(words):
    result={}
    for word in words:
        k,sep,v=word.partition('=')
        if sep and k!='name':
            result[k]=float(v)
    return result


def read_log(path):
    event, draws, processes, queue = {}, {}, {}, {}
    settings = None
    for line in path.open():
        if not line.startswith('G5_'):
            continue
        tag, *words = line.split()
        if tag == 'G5_DEVICE':
            settings=fields(words)
        elif tag in ('G5_LIVE','G5_WORKLOAD'):
            values=fields(words)
            key=tag, int(values.pop('event'))
            assert key not in event, (path,key)
            event[key]=values
        elif tag in ('G5_DRAW','G5_WORKDRAW'):
            i, pdg, value, n=map(int,words)
            draws.setdefault((tag,i,pdg),Counter())[value]+=n
        elif tag == 'G5_WORKPROC':
            i, code, n=map(int,words)
            processes.setdefault(i,Counter())[code]+=n
        elif tag in ('G5_QUEUE','G5_WORKLIVE'):
            queue[tag,int(words[0])]=list(map(int,words[1:]))
    return event,draws,processes,queue,settings


def percentile(hist,q):
    rank=q*sum(hist.values())
    for value,n in sorted(hist.items()):
        rank-=n
        if rank<=0:
            return value
    raise ValueError('empty histogram')


def emit_table(path,rows):
    with path.open("w", newline="") as dst:
        writer=csv.DictWriter(dst,list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def workload(folder,tag,draw_tag):
    sums=Counter()
    process=Counter()
    hist={pdg:Counter() for pdg in (11,-11,22)}
    for worker in range(4):
        directory=folder/tag/f'w{worker:03}'
        events,draws,counts,queues,settings=read_log(directory/'log.txt')
        for i in range(32):
            values=events['G5_WORKLOAD',i]
            assert values['charged']+values['photons']==sum(counts[i].values())
            sums.update(values)
            process.update(counts[i])
            live=queues['G5_WORKLIVE',i]
            for decile in range(10):
                sums[f"live_at_{10*decile+5}pct"]+=live[int(len(live)*(decile+0.5)/10)]
            for pdg,h in hist.items():
                h.update(draws[draw_tag,i,pdg])
    result={name:total/128 for name,total in sums.items()}
    for code,n in process.items():
        result[f"process_{code}_fraction"]=n/sum(process.values())
    for pdg,h in hist.items():
        result[f"{pdg}_draw_mean"]=sum(x*n for x,n in h.items())/sum(h.values())
        for q in (0.99,0.999):
            result[f"{pdg}_draw_q{q}"]=percentile(h,q)
    return result


def compare(cpu,gpu,dest):
    ref=workload(cpu,'profile','G5_WORKDRAW')
    model=workload(gpu,'screen','G5_DRAW')
    rows=[]
    for name in sorted(set(ref)|set(model)):
        a,b=ref.get(name,0),model.get(name,0)
        ratio=b/a if a else math.nan
        rows.append(dict(metric=name,cpu=a,gpu=b,ratio=ratio,
                         within_20pct=int(abs(ratio-1)<=0.2)))
    emit_table(dest/'workload.csv',rows)
    print('workload',sum(r['within_20pct'] for r in rows),'of',len(rows))


def timing(path,dest):
    info=json.loads((path/'timing.json').read_text())
    assert info['pool']['all_ok']
    settings=(path/'settings').read_text().split()
    gpus=int(next(x.split('=')[1] for x in settings if x.startswith('G5_WORKER_GPUS=')))
    output='G5_SHOWER_NO_OUTPUT=1' not in settings
    rows=[]
    ids=set()
    for worker in range(4):
        directory=path/'timing'/f'w{worker:03}'
        records,_,_,queues,device=read_log(directory/'log.txt')
        ids.add(device['pci'])
        clock=json.loads((directory/'bench.json').read_text())
        assert clock["n_events"]==7
        end=clock['last_end_monotonic_s']
        for ev in reversed(clock["events"]):
            i=ev["event"]
            start=end-ev['cycle_wall_s']
            r=records['G5_LIVE',i]
            assert len(queues['G5_QUEUE',i])==r['launches']
            rows.append(dict(worker=worker,local_id=i,repeat=(i-1)//2,
                             end_s=end,start_s=start,latency_ms=ev['wall_s']*1e3,
                             memory=device['used'],**r))
            end=start
    assert len(ids)==gpus
    emit_table(dest/'events.csv',rows)
    data=[]
    for rep in range(3):
        group=[r for r in rows if r['repeat']==rep]
        assert len(group)==8
        elapsed=1000*(max(r['end_s'] for r in group)-min(r['start_s'] for r in group))
        data.append(dict(repeat=rep,elapsed_ms=elapsed/8,
                         latency_max_ms=max(r['latency_ms'] for r in group),
                         **{k:sum(r[k] for r in group)/8 for k in
                            ('charged','photons','kernel_ms','exchange_ms','drain_ms','tail_ms','input_bytes','output_bytes')}))
    emit_table(dest/'repeats.csv',data)
    print("gpus",gpus,"output",output)
    print("warm median ms per event",{k:median(r[k] for r in data) for k in
        ('elapsed_ms','kernel_ms','exchange_ms','drain_ms','tail_ms')})
    print("max latency",max(r["latency_max_ms"] for r in data))
    samples=[list(map(str.strip,row)) for row in csv.reader((path/'gpu.csv').open()) if len(row)==4]
    print('device samples',len(samples),'memory MiB',max(int(s[3]) for s in samples),
          'utilization median',median(int(s[2]) for s in samples))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--profile',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if args.profile:
        compare(args.profile,args.folder,args.output)
    else:
        timing(args.folder,args.output)
