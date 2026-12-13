"""Require all diagnosed late annihilations and the original failed track to close."""
from collections import defaultdict
from pathlib import Path
import json
import sys
from direct_summary import parse

if sys.flags.optimize:
    raise RuntimeError("rest checks require assertions")
pool=Path(sys.argv[1])
production=sys.argv[2:] in (['production'],['retained'])
assert production or len(sys.argv)==2
start,n=(1040,128) if sys.argv[2:]==['retained'] else (1032,256) if production else (1024,176)
pairs=defaultdict(list)
kills=defaultdict(list)
for run in range(start,start+8,2):
    root=pool/f'run_{run}'
    log=root/'production/w000/log.txt'
    info=json.loads((root/'production.json').read_text())
    assert info['pool']['all_ok'] and info['layout']['seed']==run
    rows=list(parse(log,n))
    assert [r['key'] for r in rows]==[run*65536+i for i in range(n)]
    print('run',run,'events',len(rows),'device matches',sum(r['direct'] for r in rows))
    for line in log.open():
        assert 'G5_STACK_REJECT' not in line and 'invalid event=' not in line
        for tag in ('G5_REST_WINDOW ','G5_REST_STACK '):
            if tag not in line:
                continue
            fields=dict(item.split('=',1) for item in line.split(tag,1)[1].split())
            key=int(fields['key'])
            assert key>>16==run and key%65536<n
            track=int(fields['track'])
            energy=float(fields['energy'])
            if 'parent' in fields:
                kills[key,int(fields['parent'])].append((track,energy))
            else:
                pairs[key,track].append((int(fields['step']),int(fields['before']),int(fields['photons']),energy))

assert set(pairs)==set(kills)
found=False
for key,track in sorted(pairs):
    first,last=pairs[key,track]
    assert first[1:3]==(1,0) and last[1:3]==(0,2) and last[0]==first[0]+1
    assert abs(last[3]-1.02199782)<1.e-12
    a,b=kills[key,track]
    assert a[0]!=b[0] and max(abs(2*e-last[3]) for _,e in (a,b))<1.e-12
    if key==1030*65536+165 and first[0]==19 and abs(first[3]-0.4590023962138646)<1.e-12:
        found=True
    print(key,track,first,last,a,b)
if not production:
    assert found
print('late annihilations',len(pairs))
