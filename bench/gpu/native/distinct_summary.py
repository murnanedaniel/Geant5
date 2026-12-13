"""Validate measured event partitions without treating any event as a replica."""
from pipeline_summary import key,rows
from collections import Counter
from itertools import product
from pathlib import Path
import json
import statistics
import sys


def summarize(folder,groups=4):
    times=rows(folder/'groups.csv')
    banks=rows(folder/'banks.csv')
    cases=[(4,1,0),(4,1,1),(4,0,1)]
    assert {key(t) for t in times}=={c+(j,) for c in cases for j in range(-1,5)}
    assert len(times)==18 and len(banks)==18*4*groups
    tracks={}
    hits={}
    result={}
    for case in cases:
        wall=[]
        latency=[]
        for j in range(-1,5):
            group,=[t for t in times if key(t)==case+(j,)]
            sample=[row for row in banks if key(row)==key(group)]
            assert len(sample)==4*groups
            assert {(int(row['rank']),int(row['bank'])) for row in sample}==set(product(range(4),range(groups)))
            ms=float(group['ms_per_event'])
            for row in sample:
                rank=int(row['rank'])
                part=int(row['part'])
                assert part==int(row['bank'])
                block=groups*rank+part
                calls=Counter({k:int(row[k]) for k in ('charged','photons','ends','returns')})
                assert min(calls.values())>0 and tracks.setdefault(block,calls)==calls
                output=Counter({k:int(row[k]) for k in ('records','cells')})
                if case[1]:
                    assert min(output.values())>0 and hits.setdefault(block,output)==output
                else:
                    assert not any(output.values())
                duration=float(row['latency_ms'])
                assert 0<duration<10000 and duration<=128*ms+0.01
                assert abs(duration-sum(float(row[k]) for k in ('upload','compute','sort','copy')))<0.05
                if j>=0:
                    latency.append(duration)
            if j>=0:
                wall.append(ms)
        label='without_hits' if not case[1] else 'overlap' if case[2] else 'sequential'
        result[label]=dict(median_ms=statistics.median(wall),min_ms=min(wall),max_ms=max(wall),
                           median_bank_ms=statistics.median(latency),max_bank_ms=max(latency))
    assert len(tracks)==len(hits)==4*groups
    result['counts']=sum(tracks.values(),Counter())+sum(hits.values(),Counter())
    return result


if __name__=='__main__':
    source,out=map(Path,sys.argv[1:])
    result=summarize(source)
    out.mkdir(parents=True,exist_ok=True)
    for name in ('groups.csv','banks.csv','gpu.csv'):
        (out/name).write_bytes((source/name).read_bytes())
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
