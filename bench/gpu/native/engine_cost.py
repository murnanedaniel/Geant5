"""Tabulate native worker time without adding overlapping intervals to wall time."""
from pathlib import Path
import json
import sys


def measure(root, per=32):
    data=json.loads((root/'times.json').read_text())
    times=[]
    work=[]
    for rank in range(4):
        engine=root/'native'
        events=json.loads((engine/f'w00{rank}/bench.json').read_text())['events']
        by_id={r['event']:r for r in events}
        assert len(by_id)==len(events)==per
        for line in (engine/f'w{rank}.log').open():
            if 'G5_LIVE ' not in line:
                continue
            row=dict(x.split('=',1) for x in line.split('G5_LIVE ',1)[1].split())
            event=int(row['event'])
            record=by_id.pop(event)
            assert int(row['key'])==(43101+rank)*65536+event
            times.append(float(record['wall_s'])*1000)
            work.append(row)
        assert not by_id
    fields='launches charged photons planes output_bytes input_bytes contributions nuclear exits fallback'.split()
    info={name:sum(int(r[name]) for r in work) for name in fields}
    drain=sum(float(r['drain_ms']) for r in work)
    call=sum(float(r['exchange_ms']) for r in work)
    assert drain>=call>=0
    info.update(wall_ms=data['native']['ms_per_event'],mean_worker_event_ms=sum(times)/len(times),
                mean_worker_drain_ms=drain/len(times),mean_worker_exchange_ms=call/len(times),
                mean_worker_playback_ms=(drain-call)/len(times))
    return info


if __name__=='__main__':
    print(json.dumps(measure(Path(sys.argv[1])),indent=2))
