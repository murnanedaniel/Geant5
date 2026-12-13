"""Check ordered fast lookup and complete fallback accounting per event."""
from pathlib import Path
from collections import Counter
import sys
import json
from stageout_check import rows, read


def inspect(reference, current, shadow=None):
    total=Counter()
    for rank in range(4):
        work,bins,packets,_,_=read(current,rank)
        assert (work,bins,packets)==read(reference,rank)[:3]
        def signatures(run,checking):
            records={}
            log=(run/'native'/f'w{rank}.log').read_text()
            for rec in rows(log,'CHILD_INDEX'):
                item={k:int(v) for k,v in rec.items()}
                key=item.pop('key')
                assert key in work and key not in records
                assert item.pop('checked')==checking*item['inserted']
                assert item['inserted']==item['popped']+item['unlinked']
                assert item['top']+item['other']>=item['inserted']
                assert item['top']>=item['popped']
                records[key]=item
            assert set(records)==set(work)
            return records
        actual=signatures(current,int(shadow is None))
        if shadow:
            assert signatures(shadow,1)==actual
        for item in actual.values():
            total.update(item)
            total['events']+=1
    assert total['popped']>0 and total['events']>0
    return total


if __name__=='__main__':
    print(json.dumps(inspect(*map(Path,sys.argv[1:])),indent=2))
