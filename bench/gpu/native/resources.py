"""Keep telemetry of the full program separate from the timed device intervals."""
from collections import defaultdict
import csv
import json
from pathlib import Path
import re
import statistics
import sys

def measure(directory,build):
    with (directory/'groups.csv').open() as f:
        groups=list(csv.DictReader(f))
    with (directory/'banks.csv').open() as f:
        banks=list(csv.DictReader(f))
    staged=defaultdict(list)
    for g in groups:
        if int(g['rep'])<0 or g['overlap']!='1' or g['hits']!='1':
            continue
        samples=[r for r in banks if all(r[k]==g[k] for k in ['rep','hits','overlap'])]
        assert len(samples)==8 and len(set((r['rank'],r['bank']) for r in samples))==8
        for k in ('compute','upload','copy','sort'):
            milliseconds=sum(float(r[k]) for r in samples)
            staged[k].append(milliseconds/(4*128*float(g['ms_per_event'])))
    result={'fraction_of_four_gpu_time':{k:statistics.mean(v) for k,v in staged.items()}}
    assert len(staged['compute'])==5
    return dict(result,**hardware(directory,build))

def hardware(directory,build):
    result={}
    samples=defaultdict(list)
    with (directory/'gpu.csv').open() as f:
        for time,rank,active,memory in csv.reader(f):
            samples[int(rank)].append((int(active),int(memory)))
    result['full_program']={i:dict(samples=len(s),mean_utilization_pct=statistics.mean(v[0] for v in s),
                                   peak_mib=max(v[1] for v in s)) for i,s in samples.items()}
    assert sorted(samples)==list(range(4))
    report={}
    for record in (build/'cuda.log').read_text().split("Compiling entry function '")[1:]:
        symbol=record.split("'")[0]
        for key,ident in [('charged','7chargesILin1'),('navigation','10boundaries'),('direct','4raysILb0'),('edge','4raysILb1')]:
            if ident in symbol:
                m=re.search(r'(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads',record)
                reg=re.search(r'Used (\d+) registers',record)
                report[key]=dict(registers=int(reg[1]),frame_bytes=int(m[1]),spill_write=int(m[2]),spill_read=int(m[3]))
    assert len(report)==4
    result['compiler']=report
    return result

if __name__=='__main__':
    out=Path(sys.argv[3])
    out.write_text(json.dumps(measure(Path(sys.argv[1]),Path(sys.argv[2])),indent=2)+'\n')
