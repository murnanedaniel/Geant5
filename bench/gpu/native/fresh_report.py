"""Check per-group receipt keys and clock denominators before using delivery trials."""
from pathlib import Path
from collections import Counter, defaultdict
import csv
import statistics
import sys


def table(root, name):
    with (root / name).open() as stream:
        return list(csv.DictReader(stream))


def check_prefix(root, assignment, identities):
    assert len(assignment) == 1024
    gathered = {}
    for line in (root / 'log').read_text().splitlines():
        if line.startswith('gather_verified '):
            data = dict(word.split('=') for word in line.split()[1:])
            key = data['rank'], data['part']
            assert key not in gathered
            gathered[key] = int(data['roots'])
    sizes = Counter()
    for row in assignment:
        sizes[row['rank'], row['part']] += int(row['roots'])
    assert gathered == dict(sizes)
    pending = {(arm, rep, str(rank)) for arm in range(2) for rep in range(-1, 5)
               for rank in range(4)}
    for row in table(root, 'prefix.csv'):
        arm, rep, rank = int(row['schedule']), int(row['rep']), row['rank']
        pending.remove((arm, rep, rank))
        snapshots = int(row['snapshots'])
        assert (1 <= snapshots <= 24 if arm else snapshots == 0)
        for name, index in (('births', 2), ('ends', 0)):
            assert row[name] == identities[rank, '9'][index]
            sent = int(row['early_' + name])
            assert (0 < sent <= int(row[name]) if arm else sent == 0)
    assert not pending
    print('verified every direct upload and final prefix count')


def report(root):
    assert int((root / 'exit_code').read_text()) == 0
    assignment = table(root, 'assignment.csv')
    n = len(assignment)
    assert n in (512, 1024, 5120)
    assert sorted(int(row['event']) for row in assignment) == list(range(n))
    assert sum(int(row['roots']) for row in assignment if int(row['event']) < 512) == 21490865
    if n >= 1024:
        with (root/'mapping.csv').open() as f:
            counts = {int(r['stream']): int(r['roots']) for r in csv.DictReader(f)}
        assert {int(r['event']): int(r['roots']) for r in assignment} == counts
    if n==5120:
        keys = table(root, 'mapping.csv')
        assert len(keys)==len(counts)==5120
        assert sum(counts[k] for k in range(1024))==43517772
        for i,row in enumerate(keys):
            assert int(row['stream'])==i and int(row['run'])==1032+2*((i//128)%4)
            assert int(row['gen_event'])==128*(i//512)+(i%128)
        for row in assignment:
            assert int(row['event'])//1024 == int(row['part'])//10
        log = (root/'log').read_text().splitlines()
        complete, = [line for line in log if line.startswith('distinct_complete ')]
        values = dict(x.split('=') for x in complete.split()[1:])
        assert values['events']=='5120' and values['groups']=='200'
        assert 0<int(values['pinned'])<=180000000000 and int(values['peak_kib'])>0
        check, = [line for line in log if line.startswith('preflight_ms=')]
        assert float(check.split('=')[1])>0
        print(check,complete)
    parts = 5*n//512
    if (root / 'log').is_file():
        wide = [s for s in (root/'log').read_text().splitlines() if s.startswith('wide_groups ')]
        if wide:
            assert len(wide)==1 and n==1024
            record = dict(word.split('=') for word in wide[0].split()[1:])
            assert 0 < int(record['pinned']) <= 180000000000 and int(record['peak_kib'])>0
            assert record['parts']=='8'
            parts=8
    keys = {(str(i), str(j)) for i in range(4) for j in range(parts)}
    assert {(row['rank'], row['part']) for row in assignment} == keys
    replies = iter(table(root, 'stream.csv'))
    clocks = defaultdict(list)
    fields = ('ends', 'returns', 'births', 'records', 'cells', 'hash')
    identities = {}
    for timing in table(root, 'rates.csv'):
        # The outer driver repeats complete, separately drained calls. Each
        # stream entry describes one such call and carries passes=1.
        passes = int(timing.get('passes', 1))
        if n==5120:
            assert passes==1
        program = timing.get('schedule', 'base')
        rep = int(timing['rep'])
        ms = float(timing['ms_per_event'])
        assert 0 < ms and abs(ms*n*passes - float(timing['wall_ms'])) < 1e-5
        count = Counter()
        for _ in range(len(keys)*passes):
            r = next(replies)
            assert int(r['rep']) == rep and r.get('schedule', 'base') == program
            assert int(r['hits']) == int(r['passes']) == 1
            k = r['rank'], r['index']
            assert int(r['slot']) == int(k[1]) % 2
            items = tuple(r[f] for f in fields)
            assert identities.setdefault(k, items) == items
            count[k] += 1
        assert set(count) == keys and set(count.values()) == {passes}
        group = clocks[program, passes]
        assert rep == len(group)-1
        group.append(ms)
    assert next(replies, None) is None
    if (root / 'prefix.csv').is_file():
        assert set(clocks) == {('0', 1), ('1', 1)}
        check_prefix(root, assignment, identities)
    if n==5120:
        assert set(clocks)=={('base',1)}
    for variant, data in clocks.items():
        assert len(data) == 6
        print(variant, 'median', statistics.median(data[1:]), 'range', min(data[1:]), max(data[1:]))
    print(dict(zip(fields[:-1], (sum(int(v[i]) for v in identities.values()) for i in range(5)))))
    return clocks


if __name__ == '__main__':
    report(Path(sys.argv[1]))
