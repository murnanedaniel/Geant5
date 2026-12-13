"""Match every in-window device contribution to the full DD4hep event.

The full event can also contain deposits from other particles. Match with
multiplicity on cell, stored energy, and stored time. Check the independent
truth and index constraints separately with window/production_check.py.
"""
from pathlib import Path
import json
import sys

import awkward as ak
import numpy as np
import uproot

row = np.dtype([('event','u8'),('track','u8'),('parent','u8'),('root','u8'),('pdg','i4'),
                ('creator','i4'),('step','u8'),('cell','u8'),('collection','i4'),('center','3f4'),
                ('time','f4'),('energy','f4'),('midpoint','3f8')])
assert row.itemsize == 104
key = np.dtype([('cell','u8'),('time','f4'),('energy','f4')])


def multiset(wanted,observed):
    values, counts = np.unique(wanted,return_counts=True)
    ordered = np.sort(observed)
    have = np.searchsorted(ordered,values,'right') - np.searchsorted(ordered,values)
    return int(np.maximum(0,counts-have).sum())


def read(directory,clean=None,bank=None,entry_range=None):
    if bank is None:
        pool=json.loads(directory.parent.with_suffix('.json').read_text())
        worker=next(w for w in pool['workers'] if w['tag']==directory.name)
    else:
        worker=bank
    stats={}
    with (directory/'log.txt' if bank is None else bank['log']).open() as log:
        for line in log:
            if 'G5_LIVE ' in line:
                assert line.count('G5_LIVE ')==1
                fields=dict(word.split('=',1) for word in line.split('G5_LIVE ',1)[1].split())
                assert int(fields['event']) not in stats
                stats[int(fields['event'])]=fields
    with uproot.open(clean or directory/'edm4hep.root') as f:
        tree=f['events']
        ids=tree['EventHeader/EventHeader.eventNumber'].array()
        events=[int(x) for x in ak.flatten(ids)]
        if len(set(events))!=len(events):
            sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
            from bitwise import fingerprint
            check=fingerprint(directory/'edm4hep.root')
            if check['duplicate_copies_differing_by_collection']:
                raise ValueError("inconsistent duplicate events")
        totals=dict(events=len(set(events)),contributions=0,missing=0,duplicate_steps=0,outside=0,
                    bad_centers=0,empty_id=0,unsorted=0)
        collections=[name for name in tree.keys() if '/' not in name and
                     tree[name].typename=='vector<edm4hep::SimCalorimeterHitData>']
        assert len(collections)>=4
        headers=list(dict.fromkeys(events))
        assert len(headers)==worker['events']==len(stats)
        if bank is not None:
            assert sorted(headers)==list(range(worker['events']))
        input_file=directory/'input.hepmc3'
        if input_file.exists():
            with input_file.open() as source:
                expected=[int(line.split()[1]) for line in source if line.startswith('E ')]
            assert headers==expected, (headers,expected)
        if entry_range is not None:
            assert bank is not None and len(events)==len(headers)
            start,stop=entry_range
            assert 0<=start<stop<=len(events)
            totals['events']=stop-start
        for i,header in enumerate(events):
            if entry_range is not None and not start<=i<stop:
                continue
            if i!=events.index(header):
                continue
            event=headers.index(header) if bank is None else header
            data=np.fromfile(directory/f'contributions-{event}.bin',dtype=row)
            assert (data['event']==((worker['seed']<<16)|event)).all()
            report=stats[event]
            assert len(data)==int(report['contributions'])
            if len(data):
                changed=(np.diff(data['cell'])!=0)|(np.diff(data['collection'])!=0)
                starts=np.r_[0,1+np.flatnonzero(changed)]
                assert len(starts)==int(report['cells'])
                summed=np.add.reduceat(data['energy'].astype('f8'),starts).astype('f4').sum(dtype='f8')
                assert np.isclose(summed,float(report['cell_gev']),rtol=1.e-9,atol=1.e-10)
                assert (data['root']>0).all() and (data['track']!=data['parent']).all()
            totals['contributions']+=len(data)
            totals['empty_id']+=int(((data['cell']==0)|(data['track']==0)).sum())
            sort=np.lexsort(tuple(data[name] for name in ('step','track','cell','collection')))
            totals['unsorted']+=int((sort!=np.arange(len(data))).sum())
            totals['duplicate_steps']+=len(data)-len(np.unique(data[['track','step']]))
            time=data['time'].astype(float)-np.linalg.norm(data['center'].astype(float),axis=1)/299.792458
            totals['outside']+=int((time>25).sum())

            def get(collection,branch):
                return np.asarray(tree[f'{collection}/{collection}.{branch}'].array(
                    entry_start=i,entry_stop=i+1)[0])
            all_hits=[]
            cells=[]
            centers=[]
            for col in collections:
                cell=get(col,'cellID').astype(np.uint64)
                cells.append(cell)
                centers.append(np.stack([get(col,'position.'+c) for c in 'xyz'],axis=1))
                n=get(col,'contributions_end')-get(col,'contributions_begin')
                hits=np.empty(int(n.sum()),dtype=key)
                hits['cell']=np.repeat(cell,n)
                for field in ('time','energy'):
                    hits[field]=get(col+'Contributions',field)
                all_hits.append(hits)
            observed=np.concatenate(all_hits)
            subset=np.empty(len(data),dtype=key)
            for name in key.names:
                subset[name]=data[name]
            totals['missing']+=multiset(subset,observed)
            cell=np.concatenate(cells)
            center=np.concatenate(centers)
            order=np.argsort(cell)
            where=order[np.minimum(np.searchsorted(cell[order],data['cell']),len(cell)-1)]
            totals['bad_centers']+=int((np.max(np.abs(center[where]-data['center']),axis=1)>0.001).sum())
    return totals


if __name__=='__main__':
    result=read(Path(sys.argv[1]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2))
    print(result)
    if not result['contributions'] or any(v for k,v in result.items() if k not in ('events','contributions')):
        raise SystemExit(1)
