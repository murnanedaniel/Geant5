"""Aggregate only completed host comparisons. Failed launches retain empty clocks."""
import csv
import hashlib
import json
from pathlib import Path
import re
import sys


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def keyed(folder, pattern):
    result = {}
    for rank in range(4):
        log = (folder / 'native' / f'w{rank}.log').read_text()
        for event, *numbers in re.findall(pattern, log):
            key = rank, int(event)
            assert key not in result and key[1] in range(32)
            result[key] = tuple(map(int, numbers))
    assert len(result) == 128
    return result


def group(root, job, audit):
    test = root / f'p3-paired-{job}'
    check = root / f'p3-edm-{audit}'
    members = [r.split(':') for r in (test / 'population').read_text().splitlines()]
    first = members[0][0]
    main = test / first
    clock = main / 'times.json'
    if (check / 'recovered.json').exists():
        assert job in (63113473, 63113601, 63113775) and not clock.exists()
        clock = check / 'recovered.json'
    else:
        assert int((main / 'exit_code').read_text()) == 0
    parent = json.loads(clock.read_text())
    external = digest(check / 'external.sha256')
    for name, build, flags in members[1:]:
        trial = test / name
        row = dict(gpu=job, cpu=audit, control=first, variant=name, build=build, flags=flags,
                   external_sha256=external, eligible=0)
        if int((check / f'{name}.rejected').read_text()) != 0:
            yield row
            continue
        assert int((trial / 'exit_code').read_text()) == 0
        for i in range(4):
            data = json.loads((check / name / f'edm-{i}.json').read_text())
            assert data['identical'] and data['collections_compared'] == 37 and data['events_compared'] == 32
        report = json.loads((check / f'{name}.json').read_text())
        assert report['events'] == 128
        cost = report['cost']
        assert cost['wall_ms'] == json.loads((trial / 'times.json').read_text())['native']['ms_per_event']
        row.update(eligible=1, control_ms=parent['native']['ms_per_event'],
                   celeritas_ms=parent['external']['ms_per_event'], native_ms=cost['wall_ms'],
                   event_ms=cost['mean_worker_event_ms'], exchange_ms=cost['mean_worker_exchange_ms'],
                   playback_ms=cost['mean_worker_playback_ms'], output_bytes=cost['output_bytes'],
                   manifest_sha256=digest(check / name / 'large.sha256'))
        if job == 63113304:
            marker = r'G5_INTERIOR event=(\d+) known=(\d+)'
            events = keyed(trial, marker)
            assert events == keyed(test / 'checked', marker)
            row['interior'] = sum(x[0] for x in events.values())
        if job in (63113601, 63117451):
            marker = r'G5_PASSIVE event=(\d+) pairs=(\d+) bytes_saved=(\d+)'
            events = keyed(trial, marker)
            assert events == keyed(test / 'checked', marker)
            assert all(x[1] == x[0] * 192 for x in events.values())
            assert all(x == (0, 0) for x in keyed(main, marker).values())
            row['pairs'] = sum(x[0] for x in events.values())
            marker = r'G5_LIVE event=(\d+) [^\n]*output_bytes=(\d+)'
            baseline, packed = keyed(main, marker), keyed(trial, marker)
            assert all(baseline[k][0] - packed[k][0] == x[1] for k, x in events.items())
        if 'receipt' in build:
            counts = keyed(trial, r'G5_RECEIPT event=(\d+) retired=(\d+)')
            assert counts == keyed(main, r'G5_EMPTY event=(\d+) histories=(\d+)')
            row['retired'] = sum(x[0] for x in counts.values())
        yield row


if __name__ == '__main__':
    rows = []
    for pair in sys.argv[3:]:
        rows.extend(group(Path(sys.argv[1]), *map(int, pair.split('/'))))
    with Path(sys.argv[2]).open('w', newline='') as stream:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
