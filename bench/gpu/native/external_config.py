"""Record offload configuration and limitations of the measured Celeritas control."""
from pathlib import Path
import json
import re
import sys


def inspect(folder):
    rows=[]
    for rank in range(4):
        source=folder/f'w{rank}.log'
        text=source.read_text()
        version,=re.findall(r'Activating Celeritas version (\S+) on GPU',text)
        assert 'G5_DDSIM_DONE rc=0 ' in text and 'FATAL' not in text
        mismatch=re.search(r'Mismatch between ParticlesParams \(size (\d+)\) and user-defined offload list \(size (\d+)\)',text)
        rows.append(dict(rank=source.stem,version=version,gpu=True,
                         uses_rz_map='Using RZ covfie field map' in text,
                         coulomb_omitted='Omitting coulomb_scat' in text,
                         missing_field_action='MagFieldTrackingSetup action not found' in text,
                         import_count_warning=bool(mismatch),
                         mismatched_counts=list(map(int,mismatch.groups())) if mismatch else []))
    assert len({r['version'] for r in rows})==1
    return rows


if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
