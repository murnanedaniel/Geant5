"""Disjoint categories of truth records on the original development events."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys
import awkward as ak
import numpy as np
import uproot

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
from bitwise import EVENT_NUMBER,fingerprint


def inspect(path):
    file=path/'edm4hep.root'
    check=fingerprint(file)
    assert not check['duplicate_copies_differing_by_collection']
    result={}
    with uproot.open(file) as f:
        tree=f['events']
        ids=ak.flatten(tree[EVENT_NUMBER].array()).to_list()
        unique=list(dict.fromkeys(ids))
        assert len(unique)==32
        indices=[ids.index(i) for i in unique]
        def particles(name):
            return tree['MCParticles/MCParticles.'+name].array()[indices]
        pdg=particles('PDG')
        gen=particles('generatorStatus')
        mom2=sum(particles('momentum.'+d)**2 for d in 'xyz')
        owners=[np.zeros(len(a),dtype=np.uint8) for a in pdg]
        collections=0
        for name in tree.keys():
            if '/' in name:
                continue
            kind=tree[name].typename
            if kind=='vector<edm4hep::SimTrackerHitData>':
                flag=1
            elif kind=='vector<edm4hep::SimCalorimeterHitData>':
                name+='Contributions'
                flag=2
            else:
                continue
            collections+=1
            field=f'_{name}_particle'
            branch=tree[field+'/'+field+'.index'].array()[indices]
            for marks,values in zip(owners,branch):
                links=ak.to_numpy(values)
                assert np.all((links>=0)&(links<len(marks)))
                marks[links]|=flag
        assert collections>=4
        for i,key in enumerate(unique):
            code=ak.to_numpy(pdg[i])
            species=np.full(len(code),'other',dtype='U12')
            for k,v in [(11,'electron'),(-11,'positron'),(22,'photon'),(2112,'neutron'),(2212,'proton')]:
                species[code==k]=v
            species[np.abs(code)==211]='pion'
            species[np.abs(code)==13]='muon'
            species[np.abs(code)>=1000000000]='ion'
            status=np.where(ak.to_numpy(gen[i])>0,'generator','secondary')
            mom=np.where(ak.to_numpy(mom2[i])<0.01,'low','high')
            links=np.array(['neither','tracker','calorimeter','both'])[owners[i]]
            result[key]=Counter(zip(species,status,mom,links))
    line,=[s for s in (path/'log.txt').read_text().splitlines() if s.startswith('G5_READOUT ')]
    assert sum(sum(v.values()) for v in result.values())==int(re.search(r'particles_out=(\d+)',line)[1])
    return result


base=Path(sys.argv[1])
rank=int(sys.argv[2])
a,b=[base/parent/f'w00{rank}' for parent in ('pool-63091925/profile','pool-63109488/screen')]
records=[json.loads(w.parent.with_suffix('.json').read_text()) for w in (a,b)]
assert records[0]['input']['sha256']==records[1]['input']['sha256']
assert records[0]['layout']==records[1]['layout']
for record in records:
    worker,=[w for w in record['workers'] if w['tag']==a.name]
    assert worker['ok'] and worker['seed']==53001+rank and worker['events']==32
    assert worker['first_event']==128+rank*32
cpu,gpu=inspect(a),inspect(b)
assert cpu.keys()==gpu.keys()
with Path(sys.argv[3]).open('w',newline='') as dest:
    w=csv.writer(dest,lineterminator='\n')
    w.writerow(['worker','event','species','status','momentum','links','cpu','gpu'])
    for key in sorted(cpu):
        for label in sorted(set(cpu[key])|set(gpu[key])):
            w.writerow([rank,key,*label,cpu[key][label],gpu[key][label]])
