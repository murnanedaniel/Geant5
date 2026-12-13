"""Fixed paired variance projection, separate from the observed gate decisions."""
from pathlib import Path
import csv
import json
import math
import sys

gate=json.loads(Path(sys.argv[1]).read_text())
info=gate['info']
n=info['test_events']
assert n==info['matched_events'] and info['paired']
limit=info['threshold']
assert limit==0.001
lo,hi=0.,6.
for _ in range(60):
    mid=(lo+hi)/2
    if math.erf(mid/math.sqrt(2))<0.9:
        lo=mid
    else:
        hi=mid
rows=[]
for item in gate['quantities']:
    sigma=item['std_err']*math.sqrt(n)
    se=sigma/math.sqrt(info['reference_events'])
    probability=max(0.,math.erf((limit/se-2)/math.sqrt(2))) if se else 1.
    rows.append(dict(quantity=item['quantity'],two_se_pct_at_reference=200*se,power_at_reference=probability,
                     pairs_to_resolve=math.floor((2*sigma/limit)**2)+1,
                     pairs_for_power_90=math.ceil(((2+hi)*sigma/limit)**2)))
assert len(rows)==66
with Path(sys.argv[2]).open('x',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
print('observed pairs',n,'reference',info['reference_events'],
      'projected power >= 90%',sum(row['power_at_reference']>=0.9 for row in rows))
print(max(rows,key=lambda row:row['pairs_for_power_90']))
