"""Count completed events and verify the instrumented energy and history records."""
from pathlib import Path
import json
import sys
from direct_summary import parse


def totals(pool):
    runs=sorted(int(v.name[4:]) for v in pool.glob('run_*'))
    assert runs in ([1032,1034,1036,1038],[1040,1042,1044,1046])
    n=128 if runs[0]==1040 else 256
    seen=set()
    result={}
    times=[]
    for k in runs:
        base=pool/f'run_{k}'
        worker=base/'production/w000'
        info=json.loads((base/'production.json').read_text())
        assert info['pool']['all_ok'] and info['layout']['seed']==k
        clock=json.loads((worker/'bench.json').read_text())
        assert sorted(e['event'] for e in clock['events'])==list(range(n))
        times.append((clock['first_begin_monotonic_s'],clock['last_end_monotonic_s']))
        for row in parse(worker/'log.txt',n):
            key=row.pop('key')
            assert key>>16==k and key not in seen
            seen.add(key)
            for field,value in row.items():
                op=max if field in ('max_queued','peak_bytes','local_error') else sum
                result[field]=op((value,result.get(field,0)))
    assert len(seen)==4*n
    assert result['peak_bytes']<32000000000
    result['events']=len(seen)
    result['full_wall_ms']=1000*(max(t[1] for t in times)-min(t[0] for t in times))/len(seen)
    return result


if __name__=='__main__':
    print(json.dumps(totals(Path(sys.argv[1])),indent=2))
