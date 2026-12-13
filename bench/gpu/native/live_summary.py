"""Collect only instrumented live graph measurements and verify the readback."""
import csv
import json
from pathlib import Path
import sys

pool,audit,out=map(Path,sys.argv[1:])
out.mkdir(exist_ok=True)
fields=('event key roots reentries exits ends late fallback nuclear vacancies launches peak '
        'charged photons planes secondary sensitive contributions kernel_ms exchange_ms drain_ms '
        'max_residual deposit input_bytes output_bytes cells cell_gev sum_ms protected_late').split()
rows=[]
data=[]
for folder in sorted(pool.glob('run_*')):
    run=int(folder.name.split('_')[1])
    worker=folder/'production/w000'
    record=json.loads((worker/'bench.json').read_text())
    data.append(record)
    log=[]
    for line in (worker/'log.txt').open():
        if 'G5_LIVE ' in line:
            assert line.count('G5_LIVE ')==1
            d=dict(pair.split('=') for pair in line.split('G5_LIVE ',1)[1].split())
            log.append(dict(run=run,**{k:d[k] for k in fields}))
    log.sort(key=lambda x:int(x['event']))
    assert [int(r['key']) for r in log]==[run*65536+i for i in range(record['n_events'])]
    result=json.loads((audit/f'hits-{run}.json').read_text())
    assert result.pop('events')==len(log)
    assert result.pop('contributions')==sum(int(r['contributions']) for r in log)
    assert not any(result.values())
    rows.extend(log)
assert len(data)==4 and len(rows) in (128,512,1024)
with (out/'live.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['run']+fields,lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
result={'events':len(rows),'pool':pool.name,'audit':audit.parent.name}
result['full_wall_ms']=(max(r['last_end_monotonic_s'] for r in data)-min(r['first_begin_monotonic_s'] for r in data))*1000/len(rows)
for f in ('kernel_ms','exchange_ms','drain_ms','sum_ms'):
    result['ideal_'+f]=sum(float(r[f]) for r in rows)/(4*len(rows))
for f in ('charged','photons','planes','contributions','exits','reentries','nuclear','fallback','input_bytes','output_bytes'):
    result[f]=sum(int(r[f]) for r in rows)
print(json.dumps(result,indent=2))
(out/'live.json').write_text(json.dumps(result,indent=2)+'\n')
