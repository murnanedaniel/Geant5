"""Check the setup, branch and work receipts against two ordinary runs."""
from pathlib import Path
import json
import sys

from closed_check import check
from setup_check import inspect
from stageout_check import read

reference, trial = map(Path, sys.argv[1:])
base, label = trial.name.rsplit('-', 1)
control = trial.with_name(base+'-normal')
proof = trial.with_name(base+'-proof')
assert label in ('normal', 'proof', 'tree', 'concurrent')
assert reference.name == 'p3-whole-63119977'
for path in (reference, control, trial):
    for name in ('scope', 'first_run', 'target', 'common.sha256', 'early.sha256'):
        assert (path/name).read_bytes() == (reference/name).read_bytes()
assert (trial/'startup').read_text().strip() == ('overlap' if label=='concurrent' else 'normal')
mode = {'normal':'ordinary','proof':'shadow'}.get(label,'shared')
assert (trial/'setup').read_text().strip() == mode+' 0'
expected = [read(reference, rank)[:3] for rank in range(4)]
work, data = inspect(trial, mode, 0)
assert work == expected == [read(control, rank)[:3] for rank in range(4)]
if label != 'normal':
    result = check(control, trial, int(label=='proof'), None if label=='proof' else proof)
    assert result == json.loads((trial/'branches.json').read_text()) and result['events']==512
    data['branches'] = result
print(json.dumps(data,indent=2))
