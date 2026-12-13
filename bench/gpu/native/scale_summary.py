"""Validate the node clock and disjoint coverage of each random stream."""
import csv
import json
from pathlib import Path
import statistics
import sys


def parse(directory):
    with (directory/'clock.csv').open() as f:
        times=list(csv.DictReader(f))
    with (directory/'partitions.csv').open() as f:
        parts=list(csv.DictReader(f))
    assert len(times)==24 and len(parts)==96
    work={}
    hits={}
    results={}
    for devices in (1,4):
        for active in (0,1):
            name=f'{devices}-gpu-{"on" if active else "off"}'
            elapsed=[]
            stages={s:[] for s in ['upload','compute','sort','download']}
            for rep in range(-1,5):
                def keep(r):
                    return tuple(int(r[k]) for k in ('cards','hits','rep'))==(devices,active,rep)
                clock,=filter(keep,times)
                sample=sorted(filter(keep,parts),key=lambda x:int(x['part']))
                assert len(sample)==4
                ms=float(clock['ms_per_event'])
                assert ms>0 and abs(float(clock['wall_ms'])-64*ms)<1.e-6
                for i,r in enumerate(sample):
                    assert int(r['part'])==i and int(r['rank'])==i%devices
                    counts={k:int(r[k]) for k in ('charged','photon','planes','ends','returns','waves','peak')}
                    assert work.setdefault(i,counts)==counts
                    scored={k:int(r[k]) for k in ('contributions','cells')}
                    if active:
                        assert hits.setdefault(i,scored)==scored and min(scored.values())>0
                    else:
                        assert not any(scored.values())
                if rep>=0:
                    elapsed.append(ms)
                    for k in stages:
                        stages[k].append(sum(float(r[k]) for r in sample)/(64*devices))
            results[name]=dict(median_ms=statistics.median(elapsed),min_ms=min(elapsed),max_ms=max(elapsed),
                               stage_mean_ms={k:statistics.mean(v) for k,v in stages.items()})
    for i in range(4):
        work[i].update(hits[i])
    for label in ('on','off'):
        results['scaling_'+label]=results['1-gpu-'+label]['median_ms']/results['4-gpu-'+label]['median_ms']
    results['counts']=work
    return results


if __name__=='__main__':
    folder=Path(sys.argv[1])
    output=Path(sys.argv[2])
    output.mkdir(exist_ok=True,parents=True)
    result=parse(folder)
    for name in ('clock.csv','partitions.csv'):
        (output/name).write_bytes((folder/name).read_bytes())
    (output/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    for k,v in result.items():
        if k!='counts':
            print(k,v)
