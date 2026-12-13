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
assert abs(float(new['2012','all','e_angle']['difference_pct']))<0.25
print('photoelectric development check',new['2012','all','e_angle'])
