"""One pass over 128 distinct events on a fixed four-process layout."""
from pathlib import Path
import json
import sys
import os

per=int(os.getenv("G5_BANK_EVENTS","32"))
assert per in (32,128)
from collections import Counter

def summarize(folder,engine,threads):
    workers=[]
    controls=[]
    keys=set()
    for rank in range(4):
        log=(folder/engine/f'w{rank}.log').read_text()
        assert 'G5_DDSIM_DONE rc=0 ' in log and f'events={per} threads={threads}' in log
        assert not any(word in log for word in ('error@','Fatal Exception','nan [mm]','FATAL'))
        controls.extend(line for line in log.splitlines() if line.startswith('G5_LIBS '))
        if engine=='external':
            assert 'Activating Celeritas version' in log
        else:
            assert log.count('G5_NATIVE_DEVICE pci=')==2
            for line in log.splitlines():
                if line.startswith('G5_LIVE '):
                    values=dict(kv.split('=',1) for kv in line.split()[1:])
                    key=int(values['key'])
                    assert key==((43101+rank)<<16)+int(values['event']) and key not in keys
                    keys.add(key)
        w=folder/engine/f'w00{rank}'
        assert (w/'edm4hep.root').stat().st_size>0
        item=json.loads((w/'bench.json').read_text())
        assert sorted(e['event'] for e in item['events'])==list(range(per))
        workers.append(item)
    if engine=='native':
        assert len(keys)==4*per
    counts=[Counter(e['thread'] for e in w['events']) for w in workers]
    assert all(len(d)==threads for d in counts)
    elapsed=max(r['last_end_monotonic_s'] for r in workers)-min(r['first_begin_monotonic_s'] for r in workers)
    assert len(controls)==4 and len(set(controls))==1
    return dict(ms_per_event=1000*elapsed/(4*per),counts=counts,libraries=controls[0])

threads=int(sys.argv[2]) if len(sys.argv)>2 else 4
engines=sys.argv[3:] or ['external','native']
result={e:summarize(Path(sys.argv[1]),e,threads) for e in engines}
assert len({r['libraries'] for r in result.values()})==1
print(json.dumps(result,indent=2))
