"""Audit counts in the saved 128-event native and Celeritas files."""
from pathlib import Path
import json
import sys
import os

per=int(os.getenv("G5_BANK_EVENTS","32"))
assert per in (32,128)

import awkward as ak
import uproot

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'shower'))
from readback import read

def count(directory,rank,engine):
    worker=directory/f'w00{rank}'
    log=directory/f'w{rank}.log'
    lines=log.read_text().splitlines()
    line,=[s for s in lines if s.startswith('G5_READOUT ')]
    values=dict(x.split('=') for x in line.split()[1:])
    assert int(values['lost_links'])==0 and int(values['events'])==per
    with uproot.open(worker/'edm4hep.root') as file:
        tree=file['events']
        nums=ak.flatten(tree['EventHeader/EventHeader.eventNumber'].array()).to_list()
        assert sorted(nums)==list(range(per)),nums
        def number(name,field):
            return int(ak.sum(ak.num(tree[name+'/'+name+'.'+field].array())))
        cells=[n for n in tree.keys() if '/' not in n and tree[n].typename=='vector<edm4hep::SimCalorimeterHitData>']
        result=dict(particles=number('MCParticles','PDG'),cells=sum(number(k,'cellID') for k in cells),
                    contributions=sum(number(k+'Contributions','energy') for k in cells))
        for k,x in result.items():
            assert x==int(values[k+'_out']),(k,x,values[k+'_out'])
    if engine=='native':
        audit=read(worker,bank=dict(events=per,seed=43101+rank,log=log))
        assert not any(v for k,v in audit.items() if k not in ('events','contributions'))
        result.update(matched=audit['contributions'])
    return result

path=Path(sys.argv[1])
rank=int(sys.argv[2])
out={engine:count(path/engine,rank,engine) for engine in ['external','native']}
print(json.dumps(out,indent=2))
