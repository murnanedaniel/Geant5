"""Validate production identity and stage the original sources and EDM files."""
from pathlib import Path
import hashlib
import json
import shutil
import sys

reference,pool,out,cache=map(Path,sys.argv[1:5])
first,events=map(int,sys.argv[5:]) if len(sys.argv)>5 else (1008,32)
assert (first,events) in ((1008,32),(1016,256),(1024,256),(1032,256),(1040,128))
source=Path('/pscratch/sd/d/danieltm/geant5_gate/ref/input')
plan=json.loads(Path('results/em-tuning-2026-12-11/gate_final/drop_alone.json').read_text())
files=plan['info']['test_files_sha256']
assert len(files)==80 and plan['info']['test_events']==102400


def digest(path):
    sha=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):
            sha.update(chunk)
    return sha.hexdigest()


with (out/'reference.txt').open('w') as dst:
    for name,expected in sorted(files.items()):
        path=reference/name
        assert '/official-drop/' in name and digest(path)==expected
        print(path,file=dst)
for r in range(first,first+8,2):
    root=pool/f'run_{r}'
    info=json.loads((root/'production.json').read_text())
    layout=info['layout']
    assert layout['threads'] in (1,4) and layout['procs']==1 and info['pool']['all_ok']
    if layout['threads']==4:
        assert (events==256 and first in (1016,1024,1032)) or (first,events)==(1040,128)
    assert layout['seed']==r and layout['events_per_proc']==events and layout['first_event']==0
    hepmc=cache/'input'/f'{r}.hepmc'
    shutil.copyfile(source/hepmc.name,hepmc)
    assert info['input']['sha256']==digest(hepmc)
    (out/'input'/hepmc.name).symlink_to(source/hepmc.name)
    (out/'g4'/root.name).mkdir()
    folder=cache/'g4'/root.name
    folder.mkdir()
    shutil.copyfile(root/'production/w000/edm4hep.root',folder/'serial.root')
    (folder/'.done').write_text(digest(folder/'serial.root'))
print('production inputs checked',flush=True)
