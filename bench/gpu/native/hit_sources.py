"""Identify contributions to tracker count variance using completed files only."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
import uproot

from primary_receipts import HIT, fields, packed


def read(path):
    """An owner here is the saved hit link, possibly reassigned by truth selection."""
    rows = [defaultdict(Counter) for _ in range(32)]
    with uproot.open(path) as f:
        tree = f['events']
        event = [int(z[0]) for z in tree['EventHeader/EventHeader.eventNumber'].array(library='np')]
        assert sorted(event) == list(range(32))
        info = 'events___CollectionTypeInfo/events___CollectionTypeInfo.'
        ids = dict(zip(*[f['podio_metadata'][info + k].array()[0].tolist() for k in ('name','collectionID')]))
        assert len(set(ids.values())) == len(ids)
        primary = 'MCParticles'
        names = ['PDG', 'generatorStatus', 'vertex.x', 'vertex.y', 'vertex.z']
        owners = fields(tree, primary, names)
        birth = [packed(owners, i, names) for i in range(len(event))]
        for key in sorted(tree.keys(recursive=False)):
            if tree[key].typename != 'vector<edm4hep::SimTrackerHitData>' or key.lower().startswith('muon'):
                continue
            hit = fields(tree, key, HIT)
            links = fields(tree, f'_{key}_particle', ['index', 'collectionID'])
            for i, e in enumerate(event):
                entries = packed(hit, i, HIT)
                link = links['index'][i]
                collection = links['collectionID'][i]
                assert len(link) == len(entries) == len(collection)
                assert (collection == ids[primary]).all()
                assert ((link >= 0) & (link < len(birth[i]))).all()
                for h, p in zip(entries, birth[i][link]):
                    kind = 'EM' if abs(int(p['PDG'])) in (11,22) else 'other'
                    if p['generatorStatus']:
                        origin = 'generator'
                    elif np.hypot(p['vertex.x'], p['vertex.y']) <= 1250 and abs(p['vertex.z']) <= 3200:
                        origin = 'secondary_inside'
                    else:
                        origin = 'secondary_outside'
                    tau = float(h['time']) - np.linalg.norm([h['position.'+k] for k in 'xyz'])/299.792458
                    band = 'through_0.5_ns' if tau <= .5 else 'through_5_ns' if tau <= 5 else 'above_5_ns'
                    rows[e][(key, kind, origin, band)][(key,h.tobytes())] += 1
    return rows


def compare(reference, trial, events):
    expected = {e['event']:e for e in events}
    assert list(sorted(expected)) == list(range(32))
    count = np.array([expected[i]['candidate']-expected[i]['reference'] for i in range(32)])
    variance = np.var(count, ddof=1)
    result = {}
    for by in ['all', 'collection', 'delay', 'owner']:
        def split(row):
            groups = defaultdict(Counter)
            for (key, kind, origin, band), hits in row.items():
                bucket = dict(all='all', collection=key, delay=band, owner=origin+'_'+kind)[by]
                groups[bucket].update(hits)
            return groups
        groups = defaultdict(list)
        for i, (a,b) in enumerate(zip(reference, trial)):
            x, y = split(a), split(b)
            for k in x.keys() | y.keys():
                n, m = sum(x[k].values()), sum(y[k].values())
                same = sum((x[k] & y[k]).values())
                groups[k].append((i, n, m, same))
                if by == 'all':
                    r = expected[i]
                    assert (n,m,same) == (r['reference'],r['candidate'],r['shared'])
        part = {}
        delta = np.zeros(len(count), dtype=np.int64)
        for k in sorted(groups):
            values = np.zeros((len(count), 3), dtype=np.int64)
            for i,n,m,s in groups[k]:
                values[i] = n,m,s
            n,m,s = map(int, values.sum(axis=0))
            d = values[:,1]-values[:,0]
            delta += d
            cov = float(np.cov(d, count, ddof=1)[0,1])
            part[k] = dict(reference=n, candidate=m, shared_in_group=s, fraction=s/n if n else None,
                           sd=float(np.std(d, ddof=1)), covariance=cov,
                           variance_fraction=cov/variance if variance else None)
        assert np.array_equal(delta, count)
        assert np.isclose(sum(v['covariance'] for v in part.values()), variance)
        if by in ('collection', 'delay'):
            assert sum(v['shared_in_group'] for v in part.values()) == result['all']['all']['shared_in_group']
        result[by] = part
    return result


if __name__ == '__main__':
    cpu, trial, output = map(Path,sys.argv[1:])
    summary = json.loads((output/'summary.json').read_text())
    ref = read(cpu/'record/production/w000/edm4hep.root')
    stats = {}
    for arm in ('ordinary', 'placebo' if 'placebo' in summary else 'parents', 'consume'):
        stats[arm] = compare(ref, read(trial/arm/'w000/edm4hep.root'), summary[arm]['events'])
    (output/'sources.json').write_text(json.dumps(stats, indent=2, allow_nan=False)+'\n')
