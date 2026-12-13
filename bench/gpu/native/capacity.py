"""Attribute the four-process event clocks using each worker's explicit event and cycle timers."""
import csv
import json
from pathlib import Path
import re
import sys


def capacity(path, job, label):
    engine = path / label
    clock = json.loads((engine / 'times.json').read_text())
    count, workers = clock['events'], 4 * clock['threads']
    span = clock['ms_per_event'] * count / 1000
    available = workers * span
    event = cycles = cpu = output = filtering = exchange = 0.
    num = 0
    for k in range(4):
        w = engine / f'w00{k}'
        data = json.loads((w / 'bench.json').read_text())
        ev = data['events']
        assert sorted(row['event'] for row in ev) == list(range(count//4))
        assert len({row['thread'] for row in ev}) == workers//4
        assert all(row['cycle_wall_s'] >= row['wall_s'] > 0 for row in ev)
        event += sum(row['wall_s'] for row in ev)
        cycles += sum(row['cycle_wall_s'] for row in ev)
        cpu += sum(row['cycle_cpu_s'] for row in ev)
        log = (engine / f'w{k}.log').read_text()
        (f, o), = re.findall(r'^G5_READOUT .*filter_s=([0-9.]+) output_s=([0-9.]+)', log, re.M)
        filtering += float(f)
        output += float(o)
        if label == 'native':
            calls = re.findall(r'G5_LIVE [^\n]+ exchange_ms=([0-9.e+-]+)', log)
            assert len(calls) == count//4
            exchange += sum(map(float, calls)) / 1e3
        num += len(ev)
    assert num == count and 0 < event <= cycles <= available + 0.001 and exchange <= event
    return dict(job=job, engine=label, events=count, workers=workers, node_ms=clock['ms_per_event'],
                event_fraction=event/available, gap_fraction=(cycles-event)/available,
                outside_fraction=(available-cycles)/available, cycle_cpu_fraction=cpu/available,
                writer_fraction=output/available, filter_fraction=filtering/available,
                exchange_fraction=exchange/available if label == 'native' else '',
                outer_minus_loop_s=(clock['startup_through_exit_ms_per_event']-clock['ms_per_event'])*count/1000)


if __name__ == '__main__':
    root, output = map(Path, sys.argv[1:3])
    rows = []
    for job in sys.argv[3:]:
        folder = root / f'p3-whole-{job}'
        for label in (folder/'order').read_text().splitlines():
            rows.append(capacity(folder, job, label))
    with output.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
