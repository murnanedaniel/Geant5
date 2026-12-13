"""Localize bitwise differences in the two independently verified raw contribution streams."""
from pathlib import Path
import json
import sys

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shower'))
from readback import row
from primary_receipts import digest


def compare(root, dest, rank):
    report = json.loads((root / f'p3-connect-63118749/w00{rank}/report.json').read_text())
    run = 1040+2*rank
    assert report['run'] == run
    hashes = {}
    for name in ['p3-gate-63112424/production.sha256', 'p3-connect-63118749/large.sha256']:
        for line in (root / name).read_text().splitlines():
            sha, file = line.split(None, 1)
            hashes[root / file] = sha
    a = root / f'pool-63112417/run_{run}/production/w000'
    b = root / f'p3-whole-63118745/native/w00{rank}'
    changed = []
    total = 0
    for i in range(128):
        f, g = (d / f'contributions-{i}.bin' for d in (a, b))
        assert f.stat().st_size % row.itemsize == 0 and g.stat().st_size % row.itemsize == 0
        same = hashes[f] == hashes[g]
        assert same == (i not in report['raw_different'])
        total += g.stat().st_size // row.itemsize
        if same:
            continue
        assert digest(f) == hashes[f] and digest(g) == hashes[g]
        before, after = np.fromfile(f, dtype=row), np.fromfile(g, dtype=row)
        event = dict(event=i, before=len(before), after=len(after), fields={})
        changed.append(event)
        if len(before) != len(after):
            continue
        any_difference = np.zeros(len(before), dtype=bool)
        for field in row.names:
            x, y = before[field], after[field]
            kind = f'u{x.dtype.itemsize}'
            diff = (x.view(kind) != y.view(kind)).reshape(len(x), -1).any(axis=1)
            any_difference |= diff
            count = int(diff.sum())
            if not count:
                continue
            pos = int(np.flatnonzero(diff)[0])
            status = dict(rows=count, first_row=pos, first_track=int(before[pos]['track']),
                          first_step=int(before[pos]['step']), first_before=x[pos].tobytes().hex(),
                          first_after=y[pos].tobytes().hex())
            if x.dtype.kind == 'f':
                assert np.isfinite(x).all() and np.isfinite(y).all()
                status['max_abs'] = float(np.abs(x[diff].astype(float) - y[diff].astype(float)).max())
            event['fields'][field] = status
        event['rows'] = int(any_difference.sum())
        assert event['rows'] > 0
    assert total == report['matched']
    (dest / f'run-{run}.json').write_text(json.dumps(dict(run=run, matched=total, changed=changed), indent=1)+'\n')
    print(run, total, len(changed), sorted({key for event in changed for key in event['fields']}))


if __name__ == '__main__':
    compare(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
