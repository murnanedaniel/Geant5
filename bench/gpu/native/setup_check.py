"""Compare whole-event setup modes after the usual whole file audit."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from statistics import median
import sys

from stageout_check import FIELDS, read, require, rows


def inspect(root, mode, writers):
    folder = root / 'native'
    clock = json.loads((folder / 'times.json').read_text())
    per, threads = clock['events'] // 4, clock['threads']
    samples = defaultdict(list)
    coverage = Counter()
    signatures = []
    for rank in range(4):
        work, hist, packets, _, staged = read(root, rank)
        require(len(work) == per and not staged, 'event or staging coverage')
        signatures.append((work, hist, packets))
        log = (folder / f'w{rank}.log').read_text()
        for phase in ('EXPORT', 'TABLES', 'END'):
            reports = list(rows(log, 'SETUP_' + phase))
            require(len(reports) == threads, 'missing setup timing ' + phase)
            for record in reports:
                require(record['mode'] == mode, 'unexpected setup mode')
                if phase == 'END':
                    require(int(record['writers']) == writers, 'unexpected writer count')
                else:
                    require(int(record['nodes']) > 0, 'missing geometry')
                for k, value in record.items():
                    if k.endswith('_ms'):
                        value = float(value)
                        require(math.isfinite(value) and value >= 0, 'invalid phase clock')
                        samples[phase + '_' + k].append(value)
            if phase != 'END':
                expected = (threads if phase == 'TABLES' else 0) if mode == 'ordinary' else 1
                owners = sum(int(record['owner']) for record in reports)
                require(owners == expected, 'wrong publication count')
                coverage[phase + '_owners'] += owners
        saved = list(rows(log, 'SETUP_SAVED'))
        require(len(saved) == (per if writers else 0), 'incomplete output queue')
        seen = set()
        for record in saved:
            key = int(record['key'])
            require(key in work and key not in seen, 'unknown or duplicate event save')
            seen.add(key)
            require(int(record['records']) == work[key][FIELDS.index('contributions')], 'lost contribution')
            for k in ('work_ms', 'queue_ms'):
                value = float(record[k])
                require(math.isfinite(value) and value >= 0, 'invalid writer clock')
                samples['SAVE_' + k].append(value)
        coverage['events'] += len(work)
        coverage['async_writes'] += len(saved)
    timing = {k: dict(median=median(v), maximum=max(v)) for k, v in samples.items()}
    return signatures, dict(clock=clock, coverage=coverage, worker_ms=timing)


def compare(baseline, candidate, mode, writers):
    for file in ('common.sha256', 'device.sha256', 'first_run', 'policy', 'scope', 'target', 'startup'):
        require((baseline / file).read_bytes() == (candidate / file).read_bytes(), 'different ' + file)
    control, first = inspect(baseline, 'ordinary', 0)
    trial, second = inspect(candidate, mode, writers)
    require(control == trial, 'changed requests, work, process or draw bins, or truth recovery')
    require(first['clock']['threads'] == second['clock']['threads'], 'different worker count')
    return dict(control=first, candidate=second)


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])), indent=2))
