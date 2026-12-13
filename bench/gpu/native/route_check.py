"""Account for the ordered SD calls as well as transport over a bank or full events."""
from collections import Counter
import json
from pathlib import Path
import sys

from stageout_check import FIELDS, read, require, rows


def receipts(source, rank, mode):
    packets = read(source, rank)
    work = packets[0]
    totals, signatures = Counter(), {}
    log = (source / 'native' / f'w{rank}.log').read_text()
    for record in rows(log, 'HIT_ROUTE'):
        item = {key: int(value) for key, value in record.items()}
        key = item.pop('key')
        require(key in work and key not in signatures and item.pop('mode') == mode, 'bad route key')
        checks = item.pop('checked')
        score = work[key][FIELDS.index('sensitive')]
        require(item['used'] + item['ordinary'] == score, 'unsettled callback')
        require(0 <= checks <= item['used'] <= item['prepared'] <= score, 'unsettled score')
        if mode == 0:
            require(not item['used'], 'hint in control')
        if mode == 2:
            require(checks == item['used'], 'unchecked shadow lookup')
        signatures[key] = item
        totals.update(events=1, prepared=item['prepared'], used=item['used'],
                      ordinary=item['ordinary'], checked=checks)
    require(signatures.keys() == work.keys(), 'incomplete event receipts')
    if mode:
        require(totals['used'] and totals['checked'], 'missing DDG4 lookups')
    if mode == 1:
        require(totals['used'] > totals['checked'], 'no accelerated lookups')
    return packets[:3], signatures, totals


def check(control, trial, shadow=None):
    summary = Counter()
    for rank in range(4):
        old, prior, _ = receipts(control, rank, 0)
        data, events, totals = receipts(trial, rank, 1 if shadow else 2)
        require(data == old, 'changed packets, work or histogram')
        for key, row in events.items():
            require(row['prepared'] == prior[key]['prepared'], 'different GPU coverage')
        if shadow:
            full, expected, _ = receipts(shadow, rank, 2)
            require(data == full and events == expected, 'different callback order or selection')
        summary.update(totals)
    return summary


if __name__ == '__main__':
    print(json.dumps(check(*map(Path, sys.argv[1:])), indent=2))
