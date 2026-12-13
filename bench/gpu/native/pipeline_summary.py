"""Verify pipeline coverage, grouped wall timing and individual bank latency."""
import csv
from itertools import product
import json
import math
from pathlib import Path
import statistics
import sys


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def key(r):
    return tuple(int(r[x]) for x in ['cards','hits','overlap','rep'])


def summarize(directory):
    groups=rows(directory/'groups.csv')
    banks=rows(directory/'banks.csv')
    cases=[(4,1,0),(4,1,1),(4,0,1),(1,1,1),(1,0,1)]
    timed='concurrent_ms' in banks[0]
    if timed:
        cases=cases[:3]
    expected={c+(r,) for c in cases for r in range(-1,5)}
    assert {key(r) for r in groups}==expected and len(groups)==len(expected)
    assert len(banks)==len(expected)*20
    counters={}
    score={}
    results={}
    for width,hits,both in cases:
        c=(width,hits,both)
        warmed=[]
        latencies=[]
        for rep in range(-1,5):
            g,=[r for r in groups if key(r)==c+(rep,)]
            elapsed=float(g['ms_per_event'])
            assert math.isfinite(elapsed) and elapsed>0
            part=[r for r in banks if key(r)==key(g)]
            assert len(part)==20 and {(int(r['part']),int(r['bank'])) for r in part}==set(product(range(4),range(5)))
            if rep>=0:
                warmed.append(elapsed)
            for b in part:
                i=int(b['part'])
                assert int(b['rank'])==i%width
                time=float(b['latency_ms'])
                assert 0<time<10000 and time<=320*elapsed+0.01
                assert abs(time-sum(float(b[x]) for x in ['upload','compute','sort','copy']))<0.05
                if rep>=0:
                    latencies.append(time)
                counts={k:int(b[k]) for k in ('charged','photons','ends','returns')}
                assert counters.setdefault(i,counts)==counts and all(x>0 for x in counts.values())
                observed={k:int(b[k]) for k in ('records','cells')}
                if hits:
                    assert score.setdefault(i,observed)==observed and min(observed.values())>0
                else:
                    assert not any(observed.values())
        label=f'{width}-gpu-{"hits" if hits else "off"}-{"overlap" if both else "serial"}'
        results[label]=dict(median_ms=statistics.median(warmed),min_ms=min(warmed),max_ms=max(warmed),
                            median_latency_ms=statistics.median(latencies),max_latency_ms=max(latencies))
    if timed:
        for flag in [0,1]:
            selected=[r for r in banks if int(r['hits'])==1 and int(r['overlap'])==flag and int(r['bank'])>0 and int(r['rep'])>=0]
            results['timing_'+str(flag)]={k:statistics.median(float(r[k]) for r in selected) for k in ('concurrent_ms','upload','compute','copy')}
    for label in (() if timed else ('hits','off')):
        results[label+'_speedup']=results['1-gpu-'+label+'-overlap']['median_ms']/results['4-gpu-'+label+'-overlap']['median_ms']
    for i in range(4):
        counters[i].update(score[i])
    results['counts_per_partition']=counters
    return results


if __name__=='__main__':
    source,dest=map(Path,sys.argv[1:])
    result=summarize(source)
    dest.mkdir(parents=True,exist_ok=True)
    for name in ('groups.csv','banks.csv','gpu.csv'):
        (dest/name).write_bytes((source/name).read_bytes())
    (dest/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
