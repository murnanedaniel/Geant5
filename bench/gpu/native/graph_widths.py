"""Verify unchanged work and actual graph and reply capacity on each card."""
import json
from pathlib import Path
import sys

from stageout_check import read,rows

def inspect(original,trial):
    assert original.name=='p3-whole-63119977'
    assert (trial/'policy').read_text().strip()=='pools'
    width=int(trial.name.rsplit('-g',1)[1])
    assert width in (2,3,4)
    for name in ('scope','first_run','common.sha256','early.sha256','target'):
        assert (original/name).read_bytes()==(trial/name).read_bytes()
    control=trial.with_name(trial.name.rsplit('-',1)[0]+'-g2')
    assert (trial/'device.sha256').read_bytes()==(control/'device.sha256').read_bytes()
    baseline=(original/'device.sha256').read_text().splitlines()
    device=(trial/'device.sha256').read_text().splitlines()
    assert len(baseline)==len(device)==3 and baseline[0]==device[0]
    result=[]
    for rank in range(4):
        ref=read(original,rank)
        test=read(trial,rank)
        assert ref[:3]==test[:3] and len(test[0])==128 and not test[4]
        log=(trial/'native'/f'w{rank}.log').read_text()
        actual,=rows(log,'ACTIVE_GRAPHS')
        assert int(actual['width'])==width and int(actual['banks'])==2*width
        assert 0<int(actual['bytes'])<64000000000
        service,=rows(log,'ASYNC_SERVICE')
        assert int(service['pinned_responses'])==8*(1<<30)
        assert service['device_bytes']==actual['bytes'] and service['banks']==actual['banks']
        live=list(rows(log,'LIVE'))
        assert len(live)==128
        result.append(dict(rank=rank,graphs=width,banks=2*width,device_bytes=int(actual['bytes']),
                           events=len(live),requests=sum(test[2].values()),pageable=test[3],
                           exchange_ms=sum(float(r['exchange_ms']) for r in live)/len(live),
                           playback_ms=sum(float(r['drain_ms'])-float(r['exchange_ms']) for r in live)/len(live)))
    return result

if __name__=='__main__':
    print(json.dumps(inspect(*map(Path,sys.argv[1:])),indent=2))
