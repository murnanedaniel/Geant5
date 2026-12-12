"""Separate callback cost from API time and compare launch groupings.

The replay event pair is fixed. Sum each repeat over workers, divide by
eight events and then report the median over three passes.
"""
import csv
import json
from pathlib import Path
from statistics import median
import sys
from reduce import emit_table,fields,read_log

pool,original,dest=map(Path,sys.argv[1:])
dest.mkdir(parents=True,exist_ok=False)
assert (pool/'libraries').read_text().split()[0]==(original/'libraries').read_text().split()[0]
assert 'G5_SHOWER_COST=1' in (pool/'settings').read_text()
modes=('single','paired','packed','charged','photon')
rows=[]
host=[]
expected=0
for worker in range(4):
    path=Path('timing')/f'w{worker:03}'/'log.txt'
    stats,_,_,queues,device=read_log(pool/path)
    baseline=read_log(original/path)[0]
    costs={}
    replays={}
    for line in (pool/path).open():
        if line.startswith('G5_HOST '):
            r=fields(line.split()[1:])
            costs[int(r.pop('event'))]=r
        if line.startswith('G5_REPLAY '):
            tag,mode,*numbers=line.split()
            r=fields(numbers)
            mode=mode.split('=')[1]
            rep=int(r.pop('rep'))
            replays[mode,rep]=r
            rows.append(dict(worker=worker,mode=mode,repeat=rep,**r))
    assert len(costs)==7 and len(replays)==15
    size=0
    for event in range(1,7):
        key='G5_LIVE',event
        v=stats[key]
        assert all(v[k]==baseline[key][k] for k in v if not k.endswith('_ms') and k!='peak_bytes'),key
        cpu=costs[event]
        rest=v['drain_ms']-v['exchange_ms']-cpu['dispatch_ms']-cpu['capture_ms']
        assert rest>=0
        if event<=2:
            size+=sum(queues['G5_QUEUE',event])
        host.append(dict(worker=worker,event=event,kernel_ms=v['kernel_ms'],exchange_ms=v['exchange_ms'],
                         wire_ms=v['exchange_ms']-v['kernel_ms'],drain_ms=v['drain_ms'],
                         tail_ms=v['tail_ms'],bookkeeping_ms=rest,sum_ms=v['sum_ms'],**cpu))
    for rep in range(3):
        for mode in ('single','paired','packed'):
            assert replays[mode,rep]['checked']==size
        assert replays['charged',rep]['checked']+replays['photon',rep]['checked']==size
    expected+=size
emit_table(dest/'replay.csv',rows)
emit_table(dest/'host.csv',host)
averages=[]
for mode in modes:
    for rep in range(3):
        subset=[r for r in rows if r['mode']==mode and r['repeat']==rep]
        assert len(subset)==4
        values={k:sum(r[k] for r in subset)/8 for k in subset[0] if k not in ('mode','repeat','worker')}
        averages.append(dict(mode=mode,repeat=rep,**values))
emit_table(dest/'means.csv',averages)
report={}
for mode in modes:
    stats=[r for r in averages if r['mode']==mode]
    report[mode]={k:median(r[k] for r in stats) for k in stats[0] if k not in ('mode','repeat')}
report['host']={k:sum(r[k] for r in host)/24 for k in host[0] if k.endswith('_ms')}
report['checked_steps_per_pass']=expected
report['charged_ns']=report['charged']['kernel_ms']*1.e6/report['charged']['checked']
report['photon_ns']=report['photon']['kernel_ms']*1.e6/report['photon']['checked']
report['predicted_charged_ms']=report['charged']['checked']*8.48083e-6
report['paired_reduction']=1-report['paired']['kernel_ms']/report['single']['kernel_ms']
report['small_fraction']=report['single']['small_kernel_ms']/report['single']['kernel_ms']
report['host_small_fraction']=report['host']['small_kernel_ms']/report['host']['kernel_ms']
report['packed_factor']=report['packed']['kernel_ms']/37.2
report['events']=8
(dest/'diagnosis.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
