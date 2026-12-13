"""Require full settlement of the failed production prefix before using new data."""
from pathlib import Path
import json
import re
import sys
from direct_summary import parse

pool=Path(sys.argv[1])
keys=set()
for run in range(1016,1024,2):
    base=pool/f'run_{run}'
    meta=json.loads((base/'production.json').read_text())
    assert meta['pool']['all_ok'] and meta['layout']['seed']==run
    log=base/'production/w000/log.txt'
    text=log.read_text()
    assert 'G5_STACK_REJECT' not in text and 'G5_DDSIM_DONE rc=0 ' in text
    before,after=re.findall(r'G5_DEVICE_RANGE id=15 previous=(\S+) current=(\S+)',text)[0]
    assert float(before)>2.5276446649069584e-06>float(after)
    assert abs(float(after)-2.1222665000630205e-06)<1.e-16
    rows=list(parse(log,64))
    assert [r['key'] for r in rows]==[run*65536+i for i in range(64)]
    keys.update(r['key'] for r in rows)
    print(run,before,after,len(rows),sum(r['direct'] for r in rows))
assert len(keys)==256 and 1022*65536+56 in keys
