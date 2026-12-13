"""Partition existing q/p influence vectors, without modifying the sample."""
import csv
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
from event_summary import CLIP, clipped, frame, read, table_hashes
from physics_gate import ratio_inf, shift

STATE=['charge','px','py','pz','vx','vy','vz']
FIELDS=['fitted','changed','multiplicity','unmatched','absent']
DEN='tracks_matched'
SIGNED='res_sum_qop_rel'
ABS='res_abs_qop_rel'


def sample(folder):
    root=folder/'runs/32'
    source=folder/'run_1032.parquet'
    summary=pd.read_parquet(source).sort_values('event_id').reset_index(drop=True)
    assert sorted(summary.gen_event)==list(range(32)) and summary.gen_file.nunique()==1
    expected=json.loads(pq.read_schema(source).metadata[b'g5_inputs'])
    assert table_hashes(root)==expected
    pc=['particle_id']+STATE
    tc=['majority_particle_id','qop']
    p=read(root,'particles',['event_id']+pc)
    t=read(root,'tracks',['event_id']+tc)
    for data in (p,t):
        assert np.array_equal(data.column('event_id').to_numpy(),summary.event_id.to_numpy())
    particles=frame(p,pc).drop_duplicates(['row','particle_id'])
    charged=particles[particles.charge!=0].copy()
    assert np.isfinite(charged[STATE].to_numpy()).all()
    pos=summary.gen_event.to_numpy()
    charged['key']=[(int(pos[row]),)+tuple(values) for row,*values in
                    charged[['row']+STATE].itertuples(index=False,name=None)]
    counts=charged.key.value_counts().to_dict()
    tracks=frame(t,tc).merge(charged,left_on=['row','majority_particle_id'],
                              right_on=['row','particle_id'],how='inner')
    mom=np.hypot(np.hypot(tracks.px,tracks.py),tracks.pz)
    absolute,signed=clipped(np.asarray(tracks.qop*mom/tracks.charge-1.,dtype=float),
                            CLIP['qop_rel'],'track partition')
    for col,weights in [(DEN,None),(SIGNED,signed),(ABS,absolute)]:
        assert np.allclose(np.bincount(tracks.row,weights=weights,minlength=32),
                           summary[col],rtol=1e-12,atol=1e-12)
    values={}
    for key,qop,v in zip(tracks.key,tracks.qop,signed):
        values.setdefault(key,[]).append((qop,v))
    return summary.sort_values('gen_event'),counts,values


def partition(left,right):
    _,a,x=left
    _,b,y=right
    arrays=np.zeros((2,len(FIELDS),3,32))
    for key in sorted(set(x)|set(y)):
        one,two=x.get(key,[]),y.get(key,[])
        if key not in a or key not in b:
            group='absent'
        elif a[key]!=1 or b[key]!=1 or len(one)>1 or len(two)>1:
            group='multiplicity'
        elif not one or not two:
            group='unmatched'
        elif one[0][0]==two[0][0]:
            group='fitted'
        else:
            group='changed'
        for j,items in enumerate((one,two)):
            for _,residual in items:
                arrays[j,FIELDS.index(group),:,key[0]]+=[1,residual,abs(residual)]
    for side,sample in enumerate([left,right]):
        for i,col in enumerate((DEN,SIGNED,ABS)):
            np.testing.assert_allclose(arrays[side,:,i,:].sum(axis=0),sample[0][col],rtol=1e-11,atol=1e-11)
    return arrays


def compare(base,trial,name,plan):
    a,b=base[0],trial[0]
    assert np.array_equal(a[['run','gen_file','gen_event']],b[['run','gen_file','gen_event']])
    groups=partition(base,trial)
    for label,num,index in [('bias_qop_rel',SIGNED,1),('res_abs_qop_rel',ABS,2)]:
        u,fu=ratio_inf(a,num,DEN)
        v,fv=ratio_inf(b,num,DEN)
        scale,fs=ratio_inf(a,ABS,DEN)
        delta,se=shift(u,fu,v,fv,scale,fs,True)
        raw=plan[name,label]
        assert np.isclose(delta,float(raw['estimate']),rtol=1e-10,atol=1e-12)
        assert np.isclose(se,float(raw['se']),rtol=1e-10,atol=1e-12)
        total=(fv-fu-delta*fs)/scale
        total=np.asarray(total)
        parts=((groups[1,:,index]-v*groups[1,:,0])/b[DEN].mean()-
               (groups[0,:,index]-u*groups[0,:,0])/a[DEN].mean()-
               delta*(groups[0,:,2]-scale*groups[0,:,0])/a[DEN].mean())/scale
        np.testing.assert_allclose(parts.sum(axis=0),total,atol=1e-10)
        assert np.isclose(np.std(total,ddof=1),float(raw['dispersion']))
        fractions=parts@(total-total.mean())/np.sum((total-total.mean())**2)
        assert np.isclose(fractions.sum(),1.)
        for k,key in enumerate(FIELDS):
            yield dict(arm=name,quantity=label,group=key,reference=int(groups[0,k,0].sum()),
                       candidate=int(groups[1,k,0].sum()),dispersion=float(np.std(parts[k],ddof=1)),
                       share=float(fractions[k]),total=float(np.std(total,ddof=1)))


if __name__=='__main__':
    root=Path(sys.argv[1])
    plan={(r['arm'],r['quantity']):r for r in csv.DictReader((root/'precision.csv').open())}
    base=sample(root/'record')
    rows=[]
    for arm in ('ordinary','independent','placebo','consume'):
        rows.extend(compare(base,sample(root/arm),arm,plan))
    assert len(rows)==40
    with open('decomposition.csv','x',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)
