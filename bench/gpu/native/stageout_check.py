"""Compare async request logs and report overlap. Run the EDM and contribution checks separately."""
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

FIELDS = ('event roots reentries exits ends late fallback nuclear vacancies charged photons planes '
          'secondary dropped sensitive contributions input_bytes output_bytes resumed returned '
          'cells rest_steps protected_late').split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(log, name):
    for line in re.findall(r'G5_' + name + r' ([^\n]+)', log):
        yield dict(pair.split('=', 1) for pair in line.split())


def read(root, rank):
    log = (root / 'native' / f'w{rank}.log').read_text()
    require(log.count('G5_ASYNC_SERVICE enabled=1') == 1, 'async service disabled')
    work = {}
    for row in rows(log, 'LIVE'):
        key = int(row['key'])
        require(key not in work and key % 65536 == int(row['event']), 'invalid event key')
        require(0 <= float(row['max_residual']) < 1.e-7, 'invalid energy residual')
        work[key] = tuple(int(row[k]) for k in FIELDS)
    packets = Counter()
    pageable = 0
    for row in rows(log, 'ASYNC'):
        key = int(row['event'])
        roots, count = int(row['roots']), int(row['packets'])
        require(key in work and count >= roots > 0, 'invalid service request')
        require(row['pinned'] in {'0', '1'}, 'missing storage type')
        pageable += row['pinned'] == '0'
        packets[key, roots, count] += 1
    require(work and set(work) == {k for k, _, _ in packets}, 'incomplete async logs')
    bins = Counter(re.findall(r'G5_(?:PROCESS|DRAW) [^\n]+', log))
    require(bins, 'missing histograms')
    for name in ('EMPTY', 'INTERIOR', 'RESUME_TRUTH'):
        records = re.findall(r'G5_' + name + r' [^\n]+', log)
        require(len(records) == len(work), 'incomplete ' + name)
        if name == 'RESUME_TRUTH':
            require(all(x.endswith(' pending=0') for x in records), 'pending truth')
        bins.update(records)
    return work, bins, packets, pageable, list(rows(log, 'STAGEOUT'))


def compare(control, trial, threshold):
    totals = Counter()
    for rank in range(4):
        old, hist, expected, old_pageable, markers = read(control, rank)
        work, bins, packets, pageable, rows = read(trial, rank)
        require(not markers, 'control is staged')
        require(old == work and hist == bins, 'work or histogram mismatch on rank ' + str(rank))
        totals['events'] += len(work)
        totals['control_pageable_requests'] += old_pageable
        totals['trial_pageable_requests'] += pageable
        seen = set()
        for row in rows:
            key = int(row['key'])
            require(key in work and key not in seen, 'duplicate or unknown staged event')
            seen.add(key)
            a, b = int(row['prefix']), int(row['suffix'])
            x, y = int(row['packets_a']), int(row['packets_b'])
            require(a == abs(threshold) and int(row['early']) == int(threshold > 0), 'wrong policy')
            require(x >= a > 0 and y >= b >= 0 and (b > 0 or y == 0), 'invalid split')
            for roots, count in ((a, x), (b, y)):
                if roots:
                    entry = key, roots, count
                    require(packets[entry] > 0, 'missing request ' + str(entry))
                    packets[entry] -= 1
                    if not packets[entry]:
                        del packets[entry]
            packets[key, a+b, x+y] += 1
            totals['split_events'] += b > 0
            totals['events_with_overlap'] += float(row['overlap_ms']) > 0
            require(float(row['overlap_ms']) <= float(row['play_a_ms']), 'invalid overlap')
            for name, value in row.items():
                if name.endswith('_ms'):
                    value = float(value)
                    require(math.isfinite(value) and value >= 0, 'bad timing ' + name)
                    totals['worker_sum_' + name] += value
        eligible = {key for key, roots, _ in expected if threshold and roots >= abs(threshold)}
        require(seen == eligible, 'stageout coverage mismatch')
        require(packets == expected, 'recombined service requests differ from control')
    require(not threshold or totals['split_events'], 'no split events')
    return totals


if __name__ == '__main__':
    report = compare(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
    print(json.dumps(report, indent=2, sort_keys=True))
