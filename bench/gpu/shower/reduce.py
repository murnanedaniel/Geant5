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


def workload(folder,tag,draw_tag,dest):
    rows=[]
    device_rows=[]
    sums=Counter()
    process=Counter()
    hist={pdg:Counter() for pdg in (11,-11,22)}
    for worker in range(4):
        directory=folder/tag/f'w{worker:03}'
        events,draws,counts,queues,settings=read_log(directory/'log.txt')
        for i in range(32):
            values=events['G5_WORKLOAD',i]
            assert values['charged']+values['photons']==sum(counts[i].values())
            rows.append(dict(worker=worker,local_id=i,**values))
            sums.update(values)
            if tag=='screen':
                record=events['G5_LIVE',i]
                assert record['roots']+record['reentries']==sum(record[k] for k in ('ends','exits','resumed','returned'))
                assert record['key']==(53001+worker)*65536+i
                q=queues['G5_QUEUE',i]
                assert max(q)==record['peak'] and len(q)==record['launches']
                for decile in range(10):
                    record[f'active_at_{10*decile+5}pct']=q[int(len(q)*(decile+0.5)/10)]
                record['tail_launches']=sum(x<1024 for x in q)
                record['steps_sent']=sum(q)
                device_rows.append(dict(worker=worker,local_id=i,**record))
            process.update(counts[i])
            live=queues['G5_WORKLIVE',i]
            for decile in range(10):
                sums[f"live_at_{10*decile+5}pct"]+=live[int(len(live)*(decile+0.5)/10)]
            for pdg,h in hist.items():
                h.update(draws[draw_tag,i,pdg])
    emit_table(dest/(tag+'.csv'),rows)
    if device_rows:
        emit_table(dest/'dispatch.csv',device_rows)
    result={name:total/128 for name,total in sums.items()}
    for code,n in process.items():
        result[f"process_{code}_fraction"]=n/sum(process.values())
    emit_table(dest/(tag+'_draws.csv'),[dict(pdg=pdg,draws=x,count=n)
               for pdg,h in hist.items() for x,n in sorted(h.items())])
    for pdg,h in hist.items():
        result[f"{pdg}_draw_mean"]=sum(x*n for x,n in h.items())/sum(h.values())
        for q in (0.99,0.999):
            result[f"{pdg}_draw_q{q}"]=percentile(h,q)
    return result


def compare(cpu,gpu,dest):
    ref=workload(cpu,'profile','G5_WORKDRAW',dest)
    model=workload(gpu,'screen','G5_DRAW',dest)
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
    assert info['input']['sha256']=='e95b1b2e124da822f01bde35011adef63aa31b0330b0564e3cc291216c8bfbe8'
    settings=(path/'settings').read_text().split()
    gpus=int(next(x.split('=')[1] for x in settings if x.startswith('G5_WORKER_GPUS=')))
    output='G5_SHOWER_NO_OUTPUT=1' not in settings
    rows=[]
    ids=set()
    launch_sizes=Counter()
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
            q=queues['G5_QUEUE',i]
            assert len(q)==r['launches'] and max(q)==r['peak'] and r['key']==(43001+worker)*65536+i
            assert bool(r['cells'])==output
            if i:
                launch_sizes.update(q)
            r['tail_launches']=sum(x<1024 for x in q)
            r['steps_sent']=sum(q)
            rows.append(dict(worker=worker,local_id=i,repeat=(i-1)//2,
                             end_s=end,start_s=start,latency_ms=ev['wall_s']*1e3,
                             memory=device['used'],**r))
            end=start
    assert len(ids)==gpus
    emit_table(dest/'events.csv',rows)
    bins=[]
    low=1
    for high in (1,31,127,1023,8191,32767,131072):
        launches=sum(n for x,n in launch_sizes.items() if low<=x<=high)
        tracks=sum(n*x for x,n in launch_sizes.items() if low<=x<=high)
        bins.append(dict(min_tracks=low,max_tracks=high,launches=launches,tracks=tracks))
        low=high+1
    assert sum(b['launches'] for b in bins)==sum(launch_sizes.values())
    assert sum(b['tracks'] for b in bins)==sum(r['steps_sent'] for r in rows if r['repeat']>=0)
    emit_table(dest/'sizes.csv',bins)
    data=[]
    for rep in range(3):
        group=[r for r in rows if r['repeat']==rep]
        assert len(group)==8
        elapsed=1000*(max(r['end_s'] for r in group)-min(r['start_s'] for r in group))
        data.append(dict(repeat=rep,elapsed_ms=elapsed/8,
                         latency_max_ms=max(r['latency_ms'] for r in group),
                         **{k:sum(r[k] for r in group)/8 for k in
                            ('charged','photons','kernel_ms','exchange_ms','drain_ms','tail_ms','sum_ms','input_bytes','output_bytes')}))
    emit_table(dest/'repeats.csv',data)
    print("gpus",gpus,"output",output)
    print("warm median ms per event",{k:median(r[k] for r in data) for k in
        ('elapsed_ms','kernel_ms','exchange_ms','drain_ms','tail_ms')})
    print("max latency",max(r["latency_max_ms"] for r in data))
    samples=[list(map(str.strip,row)) for row in csv.reader((path/'gpu.csv').open()) if len(row)==4]
    busy=[s for s in samples if int(s[3])>=500]
    assert len({s[1] for s in busy})==gpus
    peak=max(int(s[3]) for s in busy)
    utilization=[int(s[2]) for s in busy]
    warm=[r for r in rows if r['repeat']>=0]
    summary=dict(job=info['slurm_job_id'],gpus=gpus,output=output,device_samples=len(busy),
                 host_worker_peak_mb=info['pool']['max_worker_peak_rss_mb'],
                 host_worker_sum_peak_gb=info['pool']['peak_sum_worker_rss_gb'],
                 outer_wall_ms=info['pool']['outer_wall_s']*1000/info['pool']['total_events'],
                 monitor_steady_ms=info['pool']['node_ms_per_event_steady'],
                 peak_mib=peak,utilization_median=median(utilization),
                 utilization_mean=sum(utilization)/len(utilization),
                 latency_max_ms=max(r['latency_ms'] for r in warm),
                 latency_overruns=sum(r['latency_ms']>60000 for r in warm),
                 peak_tracks=max(r['peak'] for r in warm),
                 launches=sum(r['launches'] for r in warm),
                 tail_launches=sum(r['tail_launches'] for r in warm),
                 registers=device['registers'],local=device['local'],occupancy=device['occupancy'],
                 pool_ms=(max(r['end_s'] for r in warm)-min(r['start_s'] for r in warm))*1000/len(warm))
    for field in data[0]:
        if field not in ('repeat','latency_max_ms'):
            summary[field]=median(r[field] for r in data)
    if gpus==4:
        # Separate processes have independent CUDA event clocks. Sum GPU
        # service over the workers, then divide by the capacity of the node.
        summary['raw_steps_per_gpu_s']=1000*sum(r['charged']+r['photons'] for r in warm)/sum(
            r['kernel_ms'] for r in warm)
        summary['balanced_kernel_ms']=summary['kernel_ms']/4
        summary['balanced_drain_ms']=summary['drain_ms']/4
    else:
        # Concurrent contexts on the same device: elapsed event times can overlap.
        for field in ('raw_steps_per_gpu_s','balanced_kernel_ms','balanced_drain_ms'):
            summary[field]=None
    (dest/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(summary)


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
