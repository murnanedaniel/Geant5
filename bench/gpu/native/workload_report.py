"""Retain the raw 38 decisions, then reconcile two measurement boundaries."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys
from direct_summary import collect


def table(folder,name):
    with (folder/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def read(folder,name):
    rows=table(folder,name)
    by_key={(int(r['worker']),int(r['local_id'])):r for r in rows}
    assert len(rows)==128 and set(by_key)=={(w,i) for w in range(4) for i in range(32)}
    return by_key


def diagnostic(folder):
    cpu,gpu,device=[read(folder,name) for name in ('profile','screen','dispatch')]
    decisions=table(folder,'workload')
    assert len(decisions)==len({r['metric'] for r in decisions})==38
    failed=[]
    for d in decisions:
        ratio=float(d['gpu'])/float(d['cpu'])
        accepted=abs(ratio-1)<=0.2
        assert abs(ratio-float(d['ratio']))<1.e-10 and int(d['within_20pct'])==accepted
        if not accepted:
            failed.append(d['metric'])
    def diff(x,y):
        a,b=statistics.mean(x),statistics.mean(y)
        ratio=b/a
        se=statistics.stdev(t-ratio*r for t,r in zip(y,x))/(a*math.sqrt(len(x)))
        return dict(cpu=a,hybrid=b,shift_percent=100*(ratio-1),two_se_percent=200*se)
    def flights(row):
        return float(row['photons'])+float(row['planes'])
    total=diff([flights(cpu[i]) for i in cpu],[flights(gpu[i]) for i in cpu])
    births=diff([float(cpu[i]['secondary']) for i in cpu],
                [float(gpu[i]['secondary'])+float(device[i]['dropped']) for i in cpu])
    original,=[r for r in table(folder,'errors') if r['quantity']=='before_drop']
    assert abs(births['shift_percent']-float(original['shift_pct']))<1.e-10
    return dict(within=len(decisions)-len(failed),outside=failed,photon_callbacks_plus_planes=total,
                before_stacking=births)


if __name__=='__main__':
    pool,folder,out=map(Path,sys.argv[1:])
    collect(pool,folder,out)
    report=diagnostic(folder)
    for name in ['errors.csv','workload.csv','totals.json','large.sha256']+[
            n+'.csv' for n in ('profile','screen','dispatch','profile_draws','screen_draws')]:
        payload=(folder/name).read_bytes()
        assert len(payload)<1000000
        (out/name).write_bytes(payload)
    for k in range(4):
        for tag in ('hits','window'):
            name=f'{tag}-{k}.json'
            payload=(folder/name).read_bytes()
            if tag=='window':
                assert json.loads(payload)['failures']==[]
            (out/name).write_bytes(payload)
    (out/'workload.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
