"""Blind uniform pilot. Only the independent audit can read old fingerprints."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

import numpy as np
import uproot

from primary_receipts import HIT, fields, packed
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'gate'))
from bitwise import fingerprint


def policy(folder):
    mode = folder / 'policy'
    return mode.read_text().strip() if mode.exists() else ''


def turn_counts(folder, arm, log, entries, descendants, hybrid=None):
    n = 4 if policy(folder) == 'every' else 3
    lanes = [1, 2, 1, 8][:n]
    expected = set(range(32))

    def parse(kind, fields, count=32):
        pattern = 'G5_' + kind + ''.join(' ' + s + r'=(\d+)' for s in fields.split())
        values = [tuple(map(int, row)) for row in re.findall(pattern, log)]
        assert len(values) == count
        return values

    direct = dict(parse('DIRECT', 'event draws'))
    turns = {e: (spill, resumes, excluded)
             for e, spill, resumes, excluded in parse('TURNS', 'event spill resumed excluded')}
    source = {e: (external, bypass) for e, external, bypass in parse('COVERAGE', 'event outside bypass')}
    pools = {(e, k): dict(turns=t, claims=c, redirects=r, misses=m, draws=d, local=f)
             for e, k, t, c, r, m, d, f in parse('POOL', 'event lane turns claims redirects misses draws local', n*32)}
    assert set(direct) == set(turns) == set(source) == expected
    assert set(pools) == {(e,k) for e in expected for k in range(n)}
    children = {int(e): (int(c), int(d)) for e,c,d in descendants}
    rows = []
    for e, primaries, mapped, overflow in (map(int, x) for x in entries):
        assert 0 < direct[e] <= primaries * 16384 and source[e][1] == 0
        parts = [pools[e, k] for k in range(n)]
        for k, row in enumerate(parts):
            assert 0 <= row['redirects'] <= row['claims'] <= lanes[k] * (1 << 20)
            assert row['claims'] <= row['draws'] <= 16 * row['claims']
            assert row['misses'] <= row['local'] <= 16 * row['misses']
        total = {k: sum(r[k] for r in parts) for k in parts[0]}
        assert total['turns'] == primaries + children[e][0]
        assert mapped == direct[e] + total['draws']
        if arm == 'parents':
            assert total['claims'] == children[e][1] == 0 and turns[e] == (0, 0, 0)
        else:
            assert overflow == total['local']
            assert children[e][1] <= total['draws'] <= children[e][1] + turns[e][0]
            if n == 4:
                assert not turns[e][2]
            elif hybrid is None:
                assert turns[e][2] > 0
            assert all(row['draws'] > 0 for row in parts[:2])
        rows.append(dict(event=e, primary=direct[e], spill=turns[e][0], resumes=turns[e][1],
                         excluded=turns[e][2], outside=source[e][0], bypass=source[e][1],
                         covered=mapped, local=overflow, pools=parts))
    if arm != 'parents':
        for k in range(n):
            assert sum(r['pools'][k]['draws'] for r in rows) > 0
    target = hybrid if hybrid is not None else folder
    (target / (arm + '-coverage.json')).write_text(json.dumps(sorted(rows, key=lambda x:x['event']),indent=1)+'\n')
    print(arm, 'draw totals', {k:sum(row[k] for row in rows) for k in
                              ['covered','outside','bypass','local','spill','resumes','excluded']})


def validate(folder, reference, arm):
    trial = folder / arm
    record = json.loads((trial / 'production.json').read_text())
    fixed = json.loads((reference / 'run_1032/production.json').read_text())
    assert record['pool']['all_ok'] and record['layout']['events_per_proc'] == 32
    assert record['input']['sha256'] == fixed['input']['sha256']
    assert record['steering_extra'] == fixed['steering_extra']
    assert record['layout']['seed'] == 1032
    assert record['layout']['first_event'] == 0
    worker = trial / 'production/w000'
    log = (worker / 'log.txt').read_text()
    entries = re.findall(r'G5_PRIMARY event=(\d+) rows=(\d+) mapped=(\d+) overflow=(\d+)', log)
    assert 'G5_LIVE ' not in log
    if arm == 'independent':
        assert not entries
    else:
        assert sorted(int(t[0]) for t in entries) == list(range(32))
        assert all(int(t[1]) > 0 and int(t[2]) > 0 for t in entries)
        descendants = re.findall(r'G5_CHILDREN event=(\d+) turns=(\d+) shared=(\d+)', log)
        assert sorted(int(t[0]) for t in descendants) == list(range(32))
        child_total = sum(int(t[2]) for t in descendants)
        assert (child_total == 0) == (arm == 'parents')
        if policy(folder) in ('hosts', 'every'):
            turn_counts(folder, arm, log, entries, descendants)
        elif (folder / 'policy').exists():
            blocks = re.findall(r'G5_BLOCKS event=(\d+) claimed=(\d+) collided=(\d+)', log)
            assert sorted(int(x[0]) for x in blocks) == list(range(32))
            assert all(0 <= int(x[1]) <= (1 << 19) for x in blocks)
            claimed = sum(int(x[1]) for x in blocks)
            assert child_total <= 32 * claimed
            if (folder / 'policy').read_text().strip() == 'retry':
                retry = re.findall(r'G5_RETRY event=(\d+) redirected=(\d+)', log)
                assert sorted(int(e) for e, _ in retry) == list(range(32))
                redirects = sum(int(n) for _, n in retry)
                assert 0 <= redirects <= claimed and (redirects == 0) == (arm == 'parents')
                print(arm, 'redirects', redirects)
            print(arm, 'descendant draws', child_total, 'blocks', claimed,
                  'collisions', sum(int(x[2]) for x in blocks))
        else:
            print(arm, 'direct child draws', child_total)
        print(arm, 'primary calls, shared slots and excess', [sum(int(x[k]) for x in entries) for k in (1, 2, 3)])
    return worker / 'edm4hep.root'


def check(folder, reference):
    path = validate(folder, reference, 'record')
    original = json.loads((reference / 'generator/g4/run_1032/edm4hep.json').read_text())
    test = fingerprint(path)
    assert not test['duplicate_entries'] and len(test['collections']) == original['collections'] == 37
    assert set(test['events']) == {str(i) for i in range(32)}
    for k, row in test['events'].items():
        assert row == original['events'][k], (k, [key for key in row if row[key] != original['events'][k][key]])
        units = {'hosts':5, 'every':13}.get(policy(folder), 2)
        assert (folder / 'uniforms' / (k + '.bin')).stat().st_size == units * (1 << 24) * 8
    (folder / 'control.json').write_text(json.dumps(test, indent=1) + '\n')
    print('exact event fingerprints', len(test['events']))


def hits(path):
    with uproot.open(path) as f:
        tree = f['events']
        nums = tree['EventHeader/EventHeader.eventNumber'].array(library='np')
        ids = [int(x[0]) for x in nums]
        assert sorted(ids) == list(range(32))
        records = [Counter() for i in ids]
        for name in sorted(tree.keys(recursive=False)):
            if tree[name].typename != 'vector<edm4hep::SimTrackerHitData>' or name.lower().startswith('muon'):
                continue
            data = fields(tree, name, HIT)
            for i, event in enumerate(ids):
                records[event].update((name, row.tobytes()) for row in packed(data, i, HIT))
    assert all(records)
    return records


def vertices(folder, arm):
    log = (folder / arm / 'production/w000/log.txt').read_text()
    events = sorted(re.findall(r'G5_VERTEX event=(\d+) primaries=(\d+) hash=(\d+)', log))
    assert sorted(int(e[0]) for e in events) == list(range(32))
    return events


def compare(folder, reference):
    ref = hits(validate(folder, reference, 'record'))
    result = {}
    for arm in ['independent', 'parents', 'consume']:
        assert vertices(folder, arm) == vertices(folder, 'record'), 'different generated vertices'
        other = hits(validate(folder, reference, arm))
        rows = [dict(event=i, stock=sum(a.values()), trial=sum(b.values()), shared=sum((a & b).values()))
                for i, (a, b) in enumerate(zip(ref, other))]
        delta = [r['trial'] - r['stock'] for r in rows]
        result[arm] = dict(shared_fraction=sum(r['shared'] for r in rows) / sum(r['stock'] for r in rows),
                           sd=float(np.std(delta, ddof=1)), events=rows)
        print(arm, result[arm]['shared_fraction'], result[arm]['sd'])
        if arm == 'consume' and policy(folder) in ('hosts', 'every'):
            reference_table = json.loads((folder / 'control.json').read_text())
            current = fingerprint(folder / arm / 'production/w000/edm4hep.root')
            assert not current['duplicate_entries'] and current['collections'] == reference_table['collections']
            assert set(current['events']) == set(reference_table['events'])
            diffs = {e:[k for k, d in data.items() if current['events'][e][k] != d]
                     for e, data in reference_table['events'].items()}
            result[arm]['differing_collections'] = diffs
            print(arm, 'identical full events', sum(not v for v in diffs.values()))
    (folder / 'draws.json').write_text(json.dumps(result, indent=1) + '\n')


if __name__ == '__main__':
    {'check': check, 'compare': compare}[sys.argv[1]](*map(Path, sys.argv[2:]))
