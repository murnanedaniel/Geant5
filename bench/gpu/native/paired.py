"""Four processes per engine and six identical bank blocks."""
import os
import json
from pathlib import Path
import statistics
import sys

result={}
for engine in (sys.argv[2:] or ['external','native']):
    folder=Path(sys.argv[1])/engine
    workers=[]
    for rank in range(4):
        log=(folder/f'w{rank}.log').read_text()
        assert 'G5_DDSIM_DONE rc=0 ' in log and 'G5_READOUT ' in log
        assert not any(word in log for word in ('error@','Fatal Exception','nan [mm]','FATAL'))
        if engine=='external':
            assert 'Activating Celeritas version' in log
        else:
            assert log.count('G5_LIVE event=')==24 and 'G5_NATIVE_DEVICE pci=' in log
        worker=folder/f'w00{rank}'
        assert (worker/'edm4hep.root').stat().st_size>0
        data=json.loads((worker/'bench.json').read_text())
        assert sorted(r['event'] for r in data['events'])==list(range(24))
        workers.append(data)
    wall=max(d['last_end_monotonic_s'] for d in workers)-min(d['first_begin_monotonic_s'] for d in workers)
    if os.getenv('G5_SAMPLE_THREADS'):
        expected=int(os.environ['G5_SAMPLE_THREADS'])
        counts=[]
        for w in workers:
            by_thread={}
            for e in w['events']:
                idx=e['thread']
                by_thread[idx]=by_thread.get(idx,0)+1
            assert len(by_thread)==expected
            counts.append(by_thread)
        result[engine]=dict(total_ms_per_event=wall*1000/96,counts=counts)
        continue
    if len({r['thread'] for w in workers for r in w['events']})>1:
        assert all(len({r['thread'] for r in w['events']})==4 for w in workers)
        warm=sum(r['cycle_wall_s'] for w in workers for r in w['events'] if r['event']>=4)
        result[engine]=dict(total_ms_per_event=wall*1000/96,warm_ideal_ms_per_event=warm*1000/(80*16))
        continue
    blocks=[[sum(e['cycle_wall_s'] for e in w['events'][4*i:4*i+4]) for w in workers] for i in range(6)]
    times=[max(b)*1000/16 for b in blocks]
    result[engine]=dict(total_ms_per_event=wall*1000/96,cycles_s=blocks,
                        warm_slowest_median_ms_per_event=statistics.median(times[1:]),
                        warm_ideal_ms_per_event=sum(map(sum,blocks[1:]))*1000/320)
print(json.dumps(result,indent=2))
