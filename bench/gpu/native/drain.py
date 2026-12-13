"""Check event identities and work before attributing host time."""
from pathlib import Path
import json
import sys

def read(folder):
    rows={}
    for i in range(4):
        for line in (folder/f'w{i}.log').open():
            if not line.startswith('G5_LIVE '):
                continue
            d=dict(x.split('=') for x in line.split()[1:])
            key=int(d['key'])
            assert key==((43101+i)<<16)+int(d['event']) and key not in rows
            rows[key]=d
    assert len(rows)==96
    return rows

a,b=map(read,map(Path,sys.argv[1:3]))
assert a.keys()==b.keys()
fields='roots reentries exits ends late fallback nuclear vacancies charged photons planes secondary sensitive contributions cells cell_gev'
result={}
for label,data in [('reference',a),('candidate',b)]:
    parallel=len(sys.argv)>3 and (sys.argv[3]=="both" or label=="candidate")
    workers=4 if parallel else 1
    if len(sys.argv)>3 and sys.argv[3]=='many':
        workers=16 if label=='candidate' else 4
    sums={k:sum(float(r[k]) for r in data.values())/(384*workers) for k in ['kernel_ms','drain_ms','exchange_ms']}
    sums['host_drain_ms']=sums['drain_ms']-sums['exchange_ms']
    result[label]=sums
result['mismatches']={k:sum(a[i][k]!=b[i][k] for i in a) for k in fields.split()}
print(json.dumps(result,indent=2))
assert not any(result['mismatches'].values())
