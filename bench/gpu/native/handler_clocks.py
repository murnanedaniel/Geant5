"""Record per-process spans without removing delayed events from the clock."""
import csv
import json
from pathlib import Path
import sys

from stageout_check import rows


def panel(root,job):
    folder=root/('p3-paired-'+job)
    for line in (folder/'population').read_text().splitlines():
        name,build,option=line.split(':')
        assert build=='63124562-courier'
        mode={'async':0,'handler1async':1,'handler2async':2}[option]
        path=folder/name
        assert int((path/'exit_code').read_text())==0
        data=json.loads((path/'times.json').read_text())['native']
        begins,ends=[],[]
        for rank in range(4):
            log=(path/'native'/f'w{rank}.log').read_text()
            handlers,=rows(log,'COURIER')
            assert int(handlers['mode'])==mode and int(handlers['handlers'])==4*int(mode>0)
            clock=json.loads((path/'native'/f'w00{rank}'/'bench.json').read_text())
            events=clock['events']
            assert sorted(e['event'] for e in events)==list(range(32))
            assert len({e['thread'] for e in events})==16
            live=list(rows(log,'LIVE'))
            assert len(live)==32 and sorted(int(r['event']) for r in live)==list(range(32))
            begins.append(clock['first_begin_monotonic_s'])
            ends.append(clock['last_end_monotonic_s'])
            for row in live:
                e=int(row['event'])
                meta,=[m for m in events if m['event']==e]
                assert int(row['key'])==((43101+rank)<<16)+e
                yield dict(job=job,arm=name,rank=rank,first=begins[-1],last=ends[-1],
                           event=e,thread=meta['thread'],wall_s=meta['wall_s'],cpu_s=meta['cpu_s'],
                           drain_ms=row['drain_ms'],exchange_ms=row['exchange_ms'],kernel_ms=row['kernel_ms'])
        expected=1000*(max(ends)-min(begins))/128
        assert abs(expected-data['ms_per_event'])<1e-7
        print(name,expected,'finish spread',max(ends)-min(ends))


if __name__=='__main__':
    result=list(panel(Path(sys.argv[1]),sys.argv[2]))
    with Path(sys.argv[3]).open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(result[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
