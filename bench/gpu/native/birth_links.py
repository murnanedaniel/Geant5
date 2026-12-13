"""Use the same development records as truth.py, adding vertex and deposit PDG diagnostics."""
from collections import Counter
from pathlib import Path
import csv
import sys
import awkward as ak
import numpy as np
import uproot
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
from bitwise import EVENT_NUMBER


def group(path):
    result={}
    with uproot.open(path/'edm4hep.root') as root:
        tree=root['events']
        ids=ak.flatten(tree[EVENT_NUMBER].array()).to_list()
        unique=list(dict.fromkeys(ids))
        assert len(unique)==32
        keep=[ids.index(i) for i in unique]
        def mc(name):
            return tree['MCParticles/MCParticles.'+name].array()[keep]
        pdg=mc('PDG')
        momentum=sum(mc('momentum.'+c)**2 for c in 'xyz')
        r2=mc('vertex.x')**2+mc('vertex.y')**2
        inside=(r2<=1250.**2)&(abs(mc('vertex.z'))<=3200.)
        gen=mc('generatorStatus')
        flags=[np.zeros(len(p),np.uint8) for p in pdg]
        for col in tree.keys():
            if '/' in col or tree[col].typename!='vector<edm4hep::CaloHitContributionData>':
                continue
            owners=tree[f'_{col}_particle/_{col}_particle.index'].array()[keep]
            particles=tree[f'{col}/{col}.PDG'].array()[keep]
            for mask,idx,source in zip(flags,owners,particles):
                idx=ak.to_numpy(idx)
                source=ak.to_numpy(source)
                assert len(idx)==len(source) and np.all((idx>=0)&(idx<len(mask)))
                mask[idx[source==22]]|=1
                mask[idx[source!=22]]|=2
        for i,key in enumerate(unique):
            species=ak.to_numpy(pdg[i])
            label=np.full(len(species),'other',dtype='U12')
            for k,name in zip([11,-11,22],['electron','positron','photon']):
                label[species==k]=name
            result[key]=Counter(zip(label,np.where(ak.to_numpy(inside[i]),'inside','outside'),
                                    np.where(ak.to_numpy(momentum[i])<.01,'low','high'),
                                    np.where(ak.to_numpy(gen[i])>0,'generator','secondary'),
                                    np.array(['none','photon','other','mixed'])[flags[i]]))
    return result


base=Path(sys.argv[1])
rank=int(sys.argv[2])
control='pool-63109488/screen'
replay=len(sys.argv)==5
sources=(control,f'pool-{sys.argv[4]}/screen') if replay else ('pool-63091925/profile',control)
a,b=[group(base/d/f'w00{rank}') for d in sources]
assert len(a)==len(b)==32 and set(a)==set(b)
with (base/f'p3-truth-63111754/worker-{rank}.csv').open() as f:
    old=list(csv.DictReader(f))
with Path(sys.argv[3]).open('w',newline='') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['worker','event','species','birth','momentum','status','linked_pdg']+(['before','after'] if replay else ['cpu','gpu']))
    for key in sorted(a):
        for tag,data in ([('gpu',a)] if replay else [('cpu',a),('gpu',b)]):
            expected=Counter()
            actual=Counter()
            for x in old:
                if int(x['event'])!=key:
                    continue
                particle=x['species'] if x['species'] in ('photon','electron','positron') else 'other'
                expected[particle,x['momentum'],x['status'],x['links'] in ('calorimeter','both')]+=int(x[tag])
            for (particle,birth,momentum,status,links),count in data[key].items():
                actual[particle,momentum,status,links!='none']+=count
            assert expected==actual
        for label in sorted(set(a[key])|set(b[key])):
            writer.writerow([rank,key,*label,a[key][label],b[key][label]])
