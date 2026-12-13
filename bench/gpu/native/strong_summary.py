"""Check fixed-work scaling, including record counts on both card assignments."""
import csv
import json
from pathlib import Path
import statistics
import sys
from resources import hardware

fields='rank hits passes rep index slot latency ends returns births records cells hash upload compute sort copy'.split()


def check(folder,build):
    log=(folder/'log').read_text().splitlines()
    checks=[int(s.split()[-1]) for s in log if s.startswith('identity ')]
    assert len(checks)==4*14+2*4 and min(checks)==max(checks)==0
    memory=[int(s.split()[2]) for s in log if s.startswith('resident ')]
    assert len(memory)==4 and max(memory)<32000000000
    assert sum(s.startswith('ancestry ') for s in log)==14
    assert sum(s.startswith('roundtrip ') for s in log)==18
    with (folder/'widths.csv').open() as f:
        rows=list(csv.DictReader(f))
    assert len(rows)==24
    work={}
    response={}
    rates={}
    for width in (1,4):
        with (folder/f'stream-{width}.csv').open() as f:
            banks=list(csv.DictReader(f,fieldnames=fields))
        assert len(banks)==480
        for score in (0,1):
            fractions={field:[] for field in ('upload','compute','sort','copy')}
            elapsed=[]
            latency=[]
            for rep in range(-1,5):
                def match(r):
                    return int(r['hits'])==score and int(r['rep'])==rep and int(r['passes'])==5
                group,=[r for r in rows if match(r) and int(r['cards'])==width]
                ms=float(group['ms_per_event'])
                assert abs(float(group['wall_ms'])-ms*640)<1.e-6
                batch=list(filter(match,banks))
                assert len(batch)==40
                parts=8//width
                assert {(int(r['rank']),int(r['index'])) for r in batch}=={
                    (i,t) for i in range(width) for t in range(5*parts)}
                if rep>=0:
                    elapsed.append(ms)
                    for field,values in fractions.items():
                        fraction=sum(float(r[field]) for r in batch)/(width*float(group['wall_ms']))
                        assert 0<fraction<=1.00001
                        values.append(fraction)
                for r in batch:
                    part=parts*int(r['rank'])+int(r['index'])%parts
                    assert int(r['slot'])==part%2
                    counts=tuple(int(r[k]) for k in ('ends','returns','births'))
                    values=tuple(int(r[k]) for k in ('records','cells','hash'))
                    assert min(counts)>0 and counts==work.setdefault(part,counts)
                    if score:
                        assert min(values)>0 and values==response.setdefault(part,values)
                    else:
                        assert not any(values)
                    delay=float(r['latency'])
                    assert 0<delay<10000 and delay<=float(group['wall_ms'])+0.1
                    assert abs(delay-sum(float(r[k]) for k in ('upload','compute','sort','copy')))<0.05
                    if rep>=0:
                        latency.append(delay)
            rates[width,score]=dict(intervals={k:statistics.median(v) for k,v in fractions.items()},
                                    median=statistics.median(elapsed),low=min(elapsed),high=max(elapsed),
                                    latency_max=max(latency),latency_median=statistics.median(latency))
    assert len(work)==len(response)==8
    assert sum(e+r-b for e,r,b in work.values())==5181324
    return dict(allocated=max(memory),keyed_checks=len(checks),
                results=[dict(hits=score,one=rates[1,score],four=rates[4,score],
                              speedup=rates[1,score]['median']/rates[4,score]['median']) for score in (1,0)],
                totals=dict(ends=sum(r[0] for r in work.values()),returns=sum(r[1] for r in work.values()),
                            births=sum(r[2] for r in work.values()),hits=sum(r[0] for r in response.values()),
                            cells=sum(r[1] for r in response.values())),**hardware(folder,build))


if __name__=='__main__':
    folder,build,out=map(Path,sys.argv[1:])
    result=check(folder,build)
    out.mkdir(parents=True,exist_ok=True)
    for name in ('log','assignment.csv','widths.csv','stream-1.csv','stream-4.csv','gpu.csv'):
        raw=(folder/name).read_bytes()
        assert len(raw)<1000000
        (out/name).write_bytes(raw)
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['results'])
