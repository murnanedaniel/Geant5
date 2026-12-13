"""Require all groups and the original output checksum at each physical width."""
import csv
import json
from pathlib import Path
import re
import statistics
import sys


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def inspect(root,control):
    assert (root/'assignment.csv').read_bytes()==(control/'assignment.csv').read_bytes()
    assert (root/'mapping.csv').read_bytes()==(control/'mapping.csv').read_bytes()
    checks={}
    fields='ends returns births records cells hash'.split()
    for row in read(control/'stream.csv'):
        k=int(row['rank']),int(row['index'])
        data=tuple(int(row[x]) for x in fields)
        assert checks.setdefault(k,data)==data
    assert len(checks)==40
    expected={(width,hits,r) for width in (1,2,4) for hits in (0,1) for r in range(-1,5)}
    timings={}
    signature={}
    rows=iter(read(root/'scaling.csv'))
    for rate in read(root/'rates.csv'):
        key=tuple(int(rate[x]) for x in ('width','hits','rep'))
        expected.remove(key)
        w,h,rep=key
        ms=float(rate['ms_per_event'])
        assert ms>0 and abs(ms*1024-float(rate['wall_ms']))<1.e-5
        remaining=set(checks)
        tail=[]
        charged=photons=planes=0
        for _ in range(40):
            row=next(rows)
            assert tuple(int(row[x]) for x in ('width','hits','rep'))==key
            k=int(row['rank']),int(row['part'])
            remaining.remove(k)
            assert int(row['device'])==k[0]%w
            assert tuple(int(row[x]) for x in fields)==(checks[k] if h else checks[k][:3]+(0,0,0))
            work=tuple(int(row[x]) for x in ('charged','photons','planes','waves','peak'))
            assert signature.setdefault(k,work)==work and min(work)>0
            charged+=work[0]
            photons+=work[1]
            planes+=work[2]
            latency=float(row['latency'])
            assert 0<latency<10000 and float(row['compute'])>0
            tail.append(latency)
        assert not remaining
        if rep>=0:
            timings.setdefault((w,h),[]).append((ms,max(tail)))
    assert not expected and next(rows,None) is None
    result=[]
    for w,h in sorted(timings):
        trials=timings[w,h]
        assert len(trials)==5
        baseline=statistics.median(x[0] for x in timings[1,h])
        values=[x[0] for x in trials]
        best=statistics.median(values)
        result.append(dict(cards=w,hits=h,minimum=min(values),median=best,maximum=max(values),
                           speedup=baseline/best,max_group_latency=max(x[1] for x in trials),
                           charged=charged,photons=photons,planes=planes))
    telemetry=read(root/'devices.csv')
    for rank in range(4):
        card=[x for x in telemetry if int(x['gpu'])==rank]
        assert len(card)>1 and all(0<=int(x['utilization'])<=100 for x in card)
        print('full_program',rank,'peak MiB',max(int(x['memory']) for x in card),
              'maximum sampled GPU use',max(int(x['utilization']) for x in card))
    log=(root/'log').read_text()
    for pattern in ('particle_only_verified', 'columns_verified'):
        keys=re.findall(pattern+r' rank=(\d+) part=(\d+)',log)
        assert sorted((int(i),int(j)) for i,j in keys)==sorted(checks)
    assert 'scaling_memory pinned=' in log and not re.search('differences [1-9]',log)
    (root/'verified.json').write_text(json.dumps(result,indent=1)+'\n')
    for row in result: print(row)


if __name__=='__main__':
    inspect(*map(Path,sys.argv[1:]))
