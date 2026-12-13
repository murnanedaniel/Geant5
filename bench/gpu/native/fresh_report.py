"""Check per-group receipt keys and clock denominators before using delivery trials."""
from pathlib import Path
from collections import Counter, defaultdict
import csv
import statistics
import sys


def table(root, name):
    with (root / name).open() as stream:
        return list(csv.DictReader(stream))


def report(root):
    assert int((root / 'exit_code').read_text()) == 0
    assignment = table(root, 'assignment.csv')
    n = len(assignment)
    assert n in (512, 1024)
    assert sorted(int(row['event']) for row in assignment) == list(range(n))
    assert sum(int(row['roots']) for row in assignment if int(row['event']) < 512) == 21490865
    if n == 1024:
        with (root/'mapping.csv').open() as f:
            counts = {int(r['stream']): int(r['roots']) for r in csv.DictReader(f)}
        assert {int(r['event']): int(r['roots']) for r in assignment} == counts
    keys = {(str(i), str(j)) for i in range(4) for j in range(5*n//512)}
    assert {(row['rank'], row['part']) for row in assignment} == keys
    replies = iter(table(root, 'stream.csv'))
    clocks = defaultdict(list)
    fields = ('ends', 'returns', 'births', 'records', 'cells', 'hash')
    identities = {}
    for timing in table(root, 'rates.csv'):
        # The outer driver repeats complete, separately drained calls. Each
        # stream entry describes one such call and carries passes=1.
        passes = int(timing.get('passes', 1))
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
    for variant, data in clocks.items():
        assert len(data) == 6
        print(variant, 'median', statistics.median(data[1:]), 'range', min(data[1:]), max(data[1:]))
    print(dict(zip(fields[:-1], (sum(int(v[i]) for v in identities.values()) for i in range(5)))))


if __name__ == '__main__':
    report(Path(sys.argv[1]))
