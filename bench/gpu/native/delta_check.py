"""Check all shadow requests before timing and account for every returned byte."""
from collections import Counter
import json
from pathlib import Path
import sys

from stageout_check import FIELDS, read, require, rows


def check(control, trial, mode):
    output = FIELDS.index('output_bytes')
    totals = Counter()
    for rank in range(4):
        old, hist, expected, _, _ = read(control, rank)
        work, bins, packets, pageable, _ = read(trial, rank)
        require(len(work) == 32 and old.keys() == work.keys(), 'changed events')
        require(hist == bins and expected == packets, 'changed work or request sizes')
        log = (trial / 'native' / f'w{rank}.log').read_text()
        receipts, savings, observed = Counter(), Counter(), Counter()
        for record in rows(log, 'JOURNAL'):
            key = int(record['event'])
            n = int(record['packets'])
            raw, encoded, total = (int(record[k]) for k in ('raw', 'encoded', 'received'))
            require(key in old and int(record['mode']) == mode, 'wrong event or mode')
            require(n == int(record['verified']) and raw == 192*n, 'missing packet comparison')
            require(0 < encoded <= total and encoded % 8 == 0, 'invalid packet length')
            receipts[key] += total
            savings[key] += raw-encoded
            observed[key, n] += 1
            totals.update(requests=1, packets=n, raw=raw, encoded=encoded, received=total)
        for (key, roots, n), count in packets.items():
            observed[key, n] -= count
        require(not any(observed.values()), 'incomplete journal log')
        for key, baseline in old.items():
            candidate = list(work[key])
            require(candidate[output] == receipts[key], 'incorrect receipt bytes')
            candidate[output] += savings[key]
            require(tuple(candidate) == baseline, 'work or bytes differ for event ' + str(key))
            totals['baseline_received'] += baseline[output]
        totals.update(events=len(work), pageable=pageable)
    return totals


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])), indent=2))
