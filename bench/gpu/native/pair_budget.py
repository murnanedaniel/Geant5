"""Conditional simulation cost at unchanged paired variance and zero true shift."""
import csv
import json
import math
from pathlib import Path
import sys


def estimate(rows,info,live):
    assert info['paired'] and info['threshold']==0.001
    assert info['matched_events']==live['events'] and len(rows)==66
    assert str(info['test_produced_by'])==live['pool'].split('-')[-1]
    assert live['full_wall_ms']>0
    costs=[]
    for row in rows:
        pairs=int(row['pairs_for_power_90'])
        costs.append(dict(quantity=row['quantity'],pairs=pairs,
                          paired_sd_factor_at_reference=max(1.,math.sqrt(pairs/info['reference_events'])),
                          target_simulation_hours=pairs*9.3/3600000,
                          measured_simulation_hours=pairs*live['full_wall_ms']/3600000))
    return sorted(costs,key=lambda r:r['pairs'],reverse=True)


if __name__=='__main__':
    root=Path(sys.argv[1])
    info=json.loads((root/'gate.json').read_text())['info']
    live=json.loads((root/'live.json').read_text())
    with (root/'projection.csv').open() as f:
        costs=estimate(list(csv.DictReader(f)),info,live)
    with (root/'planning.csv').open('w',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(costs[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(costs)
    print('largest pair estimate',costs[0])
    print('within reference',sum(c['pairs']<=info['reference_events'] for c in costs))
