"""Count paired requests and verify the same transport and playback work."""
from pathlib import Path
import json
import sys

keys='roots reentries exits ends late fallback nuclear vacancies charged photons planes secondary sensitive contributions resumed returned cells'.split()


def records(folder):
    times=json.loads((folder/'times.json').read_text())
    work={}
    solo=pairs=inputs=packets=0
    for rank in range(4):
        logs=(folder/f'native/w{rank}.log').read_text().splitlines()
        counts=set()
        for line in logs:
            if 'G5_LIVE ' in line:
                row=dict(x.split('=',1) for x in line.split('G5_LIVE ',1)[1].split())
                key=int(row['key'])
                assert key not in work and key>>16==43101+rank
                work[key]=[int(row[k]) for k in keys]
                assert float(row['max_residual'])<1.e-7
            if 'G5_JOIN ' in line:
                row=dict(x.split('=',1) for x in line.split('G5_JOIN ',1)[1].split())
                n=int(row['events'])
                assert n in (1,2)
                if n==2:
                    assert row['first']!=row['second'] and int(row['roots'])<=65536
                    pairs+=1
                else:
                    solo+=1
                inputs+=int(row['roots'])
                packets+=int(row['packets'])
                counts.add(n)
        assert counts and (2 in counts)==(folder.name=='joined')
    assert len(work)==128
    return work,dict(ms=times['native']['ms_per_event'],solo=solo,pairs=pairs,inputs=inputs,packets=packets)


root=Path(sys.argv[1])
a,first=records(root/'single')
b,second=records(root/'joined')
assert a==b and all(first[k]==second[k] for k in ('inputs','packets'))
assert first['solo']==second['solo']+2*second['pairs']
print(json.dumps(dict(single=first,joined=second,verified_events=len(a)),indent=2))
