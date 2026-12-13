"""Read all saved collections and native contributions without changing DD4hep output."""
import json
from pathlib import Path
import sys

import awkward as ak
import uproot

base = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(base / 'gpu/shower'), str(base / 'gate'), str(base / 'window')]
from bitwise import fingerprint
from readback import read
from production_check import check
from collections import Counter


def order_ok(root):
    return sorted((root/'order').read_text().splitlines())==['external','native']


def audit(root, stage, rank, engine, reference, previous=None):
    worker = stage / engine / f'w00{rank}'
    folder = root / engine / f'w00{rank}'
    clock = json.loads((root / engine / 'times.json').read_text())
    assert clock['events'] % 4 == 0 and clock['engine'] == engine
    per = clock['events'] // 4
    run = 1032 + rank * 2
    meta = json.loads((reference / f'run_{run}/production.json').read_text())
    assert (root / 'common.sha256').read_text().splitlines()[rank].split()[0] == meta['input']['sha256']
    path = folder / 'edm4hep.root'
    with uproot.open(path) as f:
        ids = ak.flatten(f['events']['EventHeader/EventHeader.eventNumber'].array()).to_list()
        assert sorted(ids) == list(range(per))
    counts = Counter()
    failures = []
    check(str(worker), counts, failures)
    assert counts['events'] == per and counts['parents'] == counts['daughters']
    assert counts['tracker_hits_out'] > .99 * counts['tracker_hits_in'] > 0
    assert all(counts[x] for x in ('particles', 'cells', 'contributions', 'tracker_and_muon_hits'))
    result = dict(engine=engine, run=run, readout=counts, failures=failures)
    complete = (root / 'full_files').is_file()
    if complete:
        from scope import SIZE, identity, read_all
        assert previous and per==SIZE and clock['threads']==32
        assert engine in ('native','external') and order_ok(root)
        result[engine+'_identical']=identity(root,previous,rank,engine,fingerprint)
    if engine == 'stock':
        digest = fingerprint(path)
        original = json.loads((reference / f'generator/g4/run_{run}/edm4hep.json').read_text())
        assert len(digest['collections']) == original['collections'] == 37 and not digest['duplicate_entries']
        result['different'] = [e for e, row in digest['events'].items() if row != original['events'][e]]
        assert len(digest['events']) == per
    receipts = (root / 'policy').is_file() and (root / 'policy').read_text().strip()=='receipts'
    pools=(root/'policy').is_file() and (root/'policy').read_text().strip()=='pools'
    if engine == 'external' and (receipts or pools or any((root / f).exists() for f in ('gang','forest'))):
        assert previous is not None and previous.name == 'p3-whole-63119977'
        assert per == 128
        baseline = previous / engine / f'w00{rank}' / 'edm4hep.root'
        assert baseline != path
        expected = None
        for ref in (baseline, path):
            digest = fingerprint(ref)
            assert not digest['duplicate_entries'] and len(digest['collections']) == 37
            assert set(digest['events']) == set(map(str, range(per)))
            if ref == path:
                assert digest['events'] == expected, 'regional Celeritas event changed'
            else:
                expected = digest['events']
        result['external_identical'] = per
    if engine == 'native':
        inspect = read_all if complete else read
        bank=dict(events=per, seed=run, log=root / engine / f'w{rank}.log')
        if receipts:
            from receipt_check import resolve
            assert not complete and per==128
            result['receipts']=resolve(root,previous,rank)
            hits = read(previous / engine / f'w00{rank}', clean=path, bank=bank)
            assert hits['contributions']*104==result['receipts']['bytes']
        else:
            hits = inspect(folder, bank=bank)
        assert not any(v for k, v in hits.items() if k not in ('contributions', 'events'))
        result['matched'] = hits['contributions']
        if previous is not None and not complete:
            prior = previous / engine / f'w00{rank}'
            policy = (root / 'policy').read_text().strip() if (root / 'policy').exists() else 'fixed'
            setup = (root / 'setup').read_text().strip() if (root / 'setup').exists() else ''
            if pools:
                assert previous.name=='p3-whole-63119977' and (stage/'pools.json').is_file()
            elif policy in ('direct', 'recover', 'sooner', 'pgo', 'forest', 'forestcheck', 'receipts') or setup == 'ordinary 0':
                a, b = [(d / 'device.sha256').read_text().splitlines() for d in (root, previous)]
                assert len(a) == len(b) == 3 and a[0] == b[0]
                assert a[1].split()[0] == b[1].split()[0]
                assert all(r[1].endswith('/libG5Transport.so') and r[2].endswith('/libGeant5Bench.so')
                           for r in (a, b))
                if policy in ('recover', 'sooner'):
                    assert a == b and (previous / 'policy').read_text().strip() == 'direct'
            else:
                assert (root / 'device.sha256').read_bytes() == (previous / 'device.sha256').read_bytes()
            stock = fingerprint(prior / 'edm4hep.root')
            test = fingerprint(path)
            previous_count = json.loads((previous / engine / 'times.json').read_text())['events'] // 4
            assert previous_count == per or (previous_count, per) == (128, 256)
            assert len(stock['collections']) == len(test['collections']) == 37
            assert len(test['events']) == per and test['duplicate_entries'] == 0
            assert len(stock['events']) == previous_count and stock['duplicate_entries'] == 0
            assert set(stock['events']) == set(map(str, range(previous_count)))
            assert all(test['events'][e] == r for e, r in stock['events'].items())
            result['native_identical'] = previous_count
    (worker / 'audit.json').write_text(json.dumps(result, indent=2)+'\n')
    if failures or result.get('different'):
        raise ValueError(result)


if __name__ == '__main__':
    audit(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4], Path(sys.argv[5]),
          Path(sys.argv[6]) if len(sys.argv) > 6 else None)
