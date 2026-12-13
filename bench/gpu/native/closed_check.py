"""Check terminal branch selection before scoring against a fully audited control."""
from collections import Counter
import json
from pathlib import Path
import sys

from stageout_check import read, rows


def check(control, trial, shadow, reference=None):
    report = Counter()
    for rank in range(4):
        data = read(trial, rank)
        assert data[:3] == read(control, rank)[:3], 'histogram, work or service request changed'
        records = {}
        log = (trial / 'native' / f'w{rank}.log').read_text()
        for row in rows(log, 'CLOSED'):
            r = {k: int(v) for k, v in row.items()}
            k = r.pop('key')
            assert k not in records and k in data[0]
            assert r.pop('shadow') == shadow
            assert r.pop('checked') == shadow * r['tracks']
            assert r['packets'] >= r['tracks'] >= 0 and r['births'] >= 0
            records[k] = r
            report.update({name: r[name] for name in ('tracks', 'packets', 'births')})
            report['events'] += 1
        assert set(records) == set(data[0])
        if reference:
            source = (reference / 'native' / f'w{rank}.log').read_text()
            expected = {}
            for row in rows(source, 'CLOSED'):
                r = {k: int(v) for k, v in row.items()}
                k = r.pop('key')
                assert k not in expected and r.pop('shadow') == 1 and r.pop('checked') == r['tracks']
                expected[k] = r
            assert records == expected
    assert report['tracks'] and report['births']
    return report


if __name__ == '__main__':
    paths = list(map(Path, sys.argv[1:]))
    print(json.dumps(check(paths[0], paths[1], int(len(paths) == 2), *paths[2:]), indent=2))
