"""Check adaptive admission and recombine service requests. Keep the independent file checks."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

from stageout_check import read, require, rows


def compare(control, trial, threshold=8192, delay=64, interval=4096, limit=2):
    total = Counter()
    for rank in range(4):
        old, hist, expected, old_pages, old_markers = read(control, rank)
        work, bins, packets, pages, markers = read(trial, rank)
        require(not markers and not old_markers, 'legacy split markers')
        require(old == work and bins == hist, 'event, histogram or truth mismatch')
        total['events'] += len(work)
        total['control_pageable'] += old_pages
        total['trial_pageable'] += pages
        full = Counter()
        parts = Counter()
        staged = set()
        log = (trial / 'native' / f'w{rank}.log').read_text()
        for record in rows(log, 'RECOVER'):
            require(tuple(int(record[x]) for x in ('threshold', 'delay', 'interval', 'limit')) ==
                    (threshold, delay, interval, limit), 'different policy')
            key, n, a, x, y, probes, soon, busy, prior = (
                int(record[k]) for k in 'key roots prefix packets_a packets_b probes soon busy prior'.split())
            require(key in work and 0 <= a <= n and n > 0, 'invalid flush')
            b = n-a
            require(x >= a and y >= b and bool(a) == bool(x) and bool(b) == bool(y), 'invalid packets')
            require(probes == soon + busy + int(a > 0) and min(soon, busy) >= 0, 'admission counts')
            if threshold and n >= threshold and key not in staged:
                end = a or n
                count = (end-threshold)//interval+1
                require(probes == count, 'skipped admission probe')
            else:
                require(probes == 0, 'unexpected admission probe')
            if a:
                require(key not in staged and threshold <= a and (a-threshold) % interval == 0,
                        'invalid prefix size')
                require(0 <= prior < limit and float(record['gather_ms']) >= delay, 'admission rules')
                staged.add(key)
                parts[key, a, x] += 1
                total['early'] += 1
                total['split'] += bool(b)
                total['preflush_active'] += float(record['preflush_ms']) > 0
            else:
                require(prior == -1, 'unexpected reservation')
                total['direct'] += 1
            if b:
                parts[key, b, y] += 1
            full[key, n, x+y] += 1
            total['busy'] += busy
            total['too_soon'] += soon
            for field in ('wait_ms', 'both_ms', 'preflush_ms'):
                value = float(record[field])
                require(math.isfinite(value) and value >= 0 and (a or not value), 'invalid timings')
                total['worker_sum_' + field] += value
        require(full == expected, 'recombined requests differ from control')
        require(parts == packets, 'published requests differ from actual submissions')
    total['exercised'] = bool(total['split'])
    return total


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1]), Path(sys.argv[2]), *map(int, sys.argv[3:])),
                     sort_keys=True, indent=2))
