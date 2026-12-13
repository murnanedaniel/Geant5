"""Resolve receipts to independently hashed bytes after the production job."""
import hashlib
from pathlib import Path

from stageout_check import rows, read


def resolve(root, previous, rank):
    assert previous.name == 'p3-whole-63119977'
    assert (root/'policy').read_text().strip() == 'receipts'
    assert (root/'setup').read_text().strip() == 'shared 0'
    for name in ('scope','target','common.sha256','early.sha256'):
        assert (root/name).read_bytes()==(previous/name).read_bytes()
    assert read(root,rank)[:3]==read(previous,rank)[:3]
    raw=root.name.endswith('-keep')
    assert raw or root.name.endswith('-digest')
    trial=root/'native'/f'w00{rank}'
    prior=previous/'native'/f'w00{rank}'
    assert len(list(trial.glob('contributions-*.bin')))==128*int(raw)
    log=(root/'native'/f'w{rank}.log').read_text()
    seen=set()
    total=0
    for row in rows(log,'RAW'):
        key=int(row['key'])
        event=key&65535
        assert key>>16==1032+rank*2 and event not in seen
        name=f'contributions-{event}.bin'
        original=(prior/name).read_bytes()
        assert len(original)==int(row['bytes'])>0 and len(original)%104==0
        assert hashlib.sha256(original).hexdigest()==row['sha256']
        if raw:
            assert original==(trial/name).read_bytes()
        seen.add(event)
        total+=len(original)
    assert seen==set(range(128))
    return dict(events=len(seen),bytes=total,source=previous.name,retained=raw)
