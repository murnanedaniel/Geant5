"""Do not release a full bank run for the rejected angular response."""
from pathlib import Path
import csv
import sys


def read(folder):
    with (folder/'summary.csv').open() as f:
        return {(row['process'],row['band'],row['metric']):row for row in csv.DictReader(f)}


root=Path(sys.argv[1])
old=read(root/'p3-final-63107032')
new=read(root/'p3-final-63107184')
assert set(new)==set(old)
for key,row in new.items():
    assert row['ref']==old[key]['ref']
    if key[0]!='2012' or key[2]!='e_angle':
        assert row['model']==old[key]['model'],key
# The 0.25% development forecast was missed. Resolve the model
# question with the direct, same-uniform Geant4 comparison. This is
# never a replacement for the downstream gate.
with (root/('p3-angle-'+sys.argv[2])/'angle.csv').open() as f:
    checks=list(csv.DictReader(f))
assert len(checks)==16
assert sum(int(x['photo']) for x in checks)==4232009
assert sum(int(x['emitted']) for x in checks)>917567
assert all(int(x['disagree'])==0 and float(x['max'])<1.e-9 for x in checks)
print('direct angular check job',sys.argv[2])
print('photoelectric development check',new['2012','all','e_angle'])
