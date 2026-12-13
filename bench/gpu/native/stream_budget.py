"""Separate transport, serial work on each compute stream and the common clock."""
from pathlib import Path
import csv
import json
import statistics
import sys

from continuous_summary import calculate,table
from resources import hardware


def explain(directory,build):
    summary=calculate(directory)
    groups=table(directory/'rates.csv')
    banks=table(directory/'stream.csv')
    results={}
    for passes in (1,5,20):
        if f'hits1_passes{passes}' not in summary:
            continue
        n=128*passes
        clocks=[]
        for rep in range(5):
            def keep(r):
                return r['hits']=='1' and int(r['rep'])==rep and int(r['passes'])==passes
            group,=filter(keep,groups)
            by_rank=[]
            for rank in range(4):
                rows=[r for r in banks if keep(r) and int(r['rank'])==rank]
                assert len(rows)==passes*(1 if directory.name in ('resident','banks32','overlap32','lean32','coalesced32','only32') else 2)
                times={k:sum(float(r[k]) for r in rows)/n for k in ('upload','compute','sort','copy')}
                times['serial']=times['upload']+times['compute']+times['sort']
                by_rank.append(times)
            clock=float(group['wall_ms'])/n
            serial=max(x['serial'] for x in by_rank)
            assert serial<=clock+0.001
            clocks.append(dict(wall_ms=clock,transport_max_ms=max(x['compute'] for x in by_rank),
                               stream_max_ms=serial,difference_ms=clock-serial,
                               compute_fraction=sum(x['compute'] for x in by_rank)/(4*clock),
                               copy_fraction=sum(x['copy'] for x in by_rank)/(4*clock)))
        medians={k:statistics.median(r[k] for r in clocks) for k in clocks[0]}
        assert abs(medians['wall_ms']-summary[f'hits1_passes{passes}']['median'])<1.e-6
        results[str(passes)]=dict(medians=medians,repetitions=clocks)
    return dict(variant=directory.name,build=build.name,passes=results,**hardware(directory,build))


if __name__=='__main__':
    directory,build,out=map(Path,sys.argv[1:])
    result=explain(directory,build)
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(result['passes']['5']['medians'])
