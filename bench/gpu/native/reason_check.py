"""Reconcile particle retention with the changes to full-truth bookkeeping alone."""
from collections import Counter
from pathlib import Path
import csv
import json
import re
import sys
from direct_summary import parse


def inspect(worker):
    text=(worker/'log.txt').read_text()
    counts=list(parse(worker/'log.txt',32))
    lines,=[s for s in text.splitlines() if s.startswith('G5_READOUT ')]
    assert 'lost_links=0' in lines
    return counts,int(re.search(r'particles_out=(\d+)',lines)[1]),text


base,out,job=map(str,sys.argv[1:])
report=Counter()
for rank in range(4):
    def directory(id):
        return Path(base)/f'pool-{id}/screen'/f'w00{rank}'
    previous,current=directory('63109488'),directory(job)
    a,b=[json.loads(p.parent.with_suffix('.json').read_text()) for p in (previous,current)]
    assert a['layout']==b['layout'] and a['input']['sha256']==b['input']['sha256']
    old,na,_=inspect(previous)
    new,nb,log=inspect(current)
    for first,second in zip(old,new):
        for key in first:
            if key not in ('local_error','batch_error_sum','peak_bytes'):
                assert first[key]==second[key],(rank,key,first[key],second[key])
    restored=re.findall(r'G5_RESUME_TRUTH recovered=(\d+) pending=(\d+)',log)
    assert len(restored)==32 and all(int(y)==0 for _,y in restored)
    report['recovered']+=sum(int(x) for x,_ in restored)
    report['matched']+=sum(r['direct'] for r in new)
    with (Path(out)/f'worker-{rank}.csv').open() as f:
        rows=list(csv.DictReader(f))
    for label,value in [('before',na),('after',nb)]:
        assert sum(int(r[label]) for r in rows)==value
        report[label]+=value
        report[label+'_inside_high']+=sum(int(r[label]) for r in rows
            if r['momentum']=='high' and r['birth']=='inside' and r['species'] in ('electron','positron'))
        report[label+'_photon_other']+=sum(int(r[label]) for r in rows
            if r['species']=='photon' and r['linked_pdg']=='other')
print(json.dumps(dict(report),indent=2))
