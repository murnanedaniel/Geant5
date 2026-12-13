"""Classify device intervals without charging overlapping kernels twice."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys


def union(events):
    end = 0
    busy = 0
    for a, b in sorted(events):
        assert 0 < a <= b
        busy += max(0, b - max(a, end))
        end = max(end, b)
    return busy


def kind(name):
    for tag in ['boundaries', 'charges', 'collide', 'beginWave', 'nextWave', 'seed', 'scatter',
                'cells', 'reduceEnergy', 'arrange', 'buildKeys']:
        if tag in name:
            return tag
    if 'rays' in name:
        return 'retry' if 'Lb1E' in name else 'rays'
    if 'cub' in name:
        return 'sort'
    if name.startswith('copy'):
        return name
    return 'other'


def analyze(root, dest):
    assert int((root / 'exit_code').read_text()) == 0
    assert 'complete activity capture' in (root / 'log').read_text()
    ranks = defaultdict(list)
    with (root / 'activity.tsv').open() as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            ranks[int(row['device'])].append(row)
    assert set(ranks) == set(range(4))
    rates = list(csv.DictReader((root / 'rates.csv').open()))
    assert len(rates) == 2 and int(rates[-1]['rep']) == 0 and rates[-1]['passes'] == '1'
    rows = list(csv.DictReader((root / 'stream.csv').open()))
    assert len(rows) == 40
    def signature(rep):
        item = [(r['rank'], r['index'], r['ends'], r['returns'], r['births'], r['records'],
                 r['cells'], r['hash']) for r in rows if int(r['rep']) == rep]
        assert len(item) == 20 and len(set(x[:2] for x in item)) == 20
        return sorted(item)
    assert signature(-1) == signature(0)
    total = float(rates[-1]['wall_ms']) * 1e6
    data = {}
    for device, records in sorted(ranks.items()):
        work, copies, calls, regs, local = defaultdict(list), [], Counter(), Counter(), Counter()
        bytes_out = 0
        for r in records:
            category = kind(r['name'])
            t = int(r['begin']), int(r['end'])
            if category.startswith('copy'):
                copies.append(t)
                if category == 'copy2':
                    bytes_out += int(r['bytes'])
            else:
                work[category].append(t)
                regs[category] = max(regs[category], int(r['registers']))
                local[category] = max(local[category], int(r['local_bytes']))
            calls[category] += 1
        assert calls['seed'] == 5 and calls['beginWave'] == calls['nextWave'] > 5
        assert calls['charges'] == calls['boundaries'] == calls['beginWave']
        assert calls['collide'] == 10*calls['beginWave'] and copies and bytes_out > 0
        kernels = [x for spans in work.values() for x in spans]
        active, moving, busy = union(kernels), union(copies), union(kernels + copies)
        assert 0 < active <= busy <= total
        durations = {k: sum(end-start for start, end in v) for k, v in work.items()}
        kernel_sum = sum(durations.values())
        data[device] = dict(calls=calls, kernel_sum_ms=kernel_sum/1e6,
                            by_kernel_ms={k: v/1e6 for k, v in durations.items()},
                            registers=regs, local_bytes=local,
                            charged_share=(durations['charges']+durations['boundaries'])/kernel_sum,
                            active_ms=active/1e6, copy_ms=moving/1e6, bytes_out=bytes_out,
                            overlap_ms=(active+moving-busy)/1e6, observed_busy_ms=busy/1e6,
                            other_ms=(total-busy)/1e6,
                            final_dma_tail_ms=max(0,max(t[1] for t in copies)-max(t[1] for t in kernels))/1e6)
    (dest/'activity.json').write_text(json.dumps(dict(profiled_ms=total/1e6, devices=data), indent=2)+'\n')
    for dev, d in data.items():
        print(dev, 'waves', d['calls']['beginWave'], 'charged share', d['charged_share'],
              'active', d['active_ms'], 'other', d['other_ms'], 'final DMA', d['final_dma_tail_ms'])


if __name__ == '__main__':
    analyze(*map(Path, sys.argv[1:]))
