"""Release the distinct suspension sample only on successful transport and file checks."""
from pathlib import Path
import json
import sys

audit=Path(sys.argv[1])
info=json.loads((audit/'summary.json').read_text())
assert info['before']==975236 and info['before_inside_high']==11613
assert info['recovered']>0 and info['after_inside_high']>info['before_inside_high']
assert info['matched']==28196658
assert sum(s.endswith(': OK') for s in (audit/'verified').read_text().splitlines())==128
total=0
for k in range(4):
    window=json.loads((audit/f'window-{k}.json').read_text())
    hits=json.loads((audit/f'hits-{k}.json').read_text())
    assert window['failures']==[] and hits.pop('events')==32
    total+=hits.pop('contributions')
    assert not any(hits.values())
assert total==info['matched']
print('development readback verified',total,info['recovered'])
