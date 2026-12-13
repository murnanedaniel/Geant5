"""Audit process start and finish skew for each checked regional comparison."""
from pathlib import Path
from collections import defaultdict
import csv
import json
import math
import sys


def inspect(root):
    pairs=defaultdict(dict)
    with (root/'whole.csv').open() as f:
        for row in csv.DictReader(f):
            job=row['job']
            run=root/job
            if not (run/'scope').is_file() or (run/'scope').read_text().strip()!='early':
                continue
            name=row['engine']
            assert name not in pairs[job] and name in ('native','external')
            clock=json.loads((run/name/'times.json').read_text())
            starts,ends=clock['first'],clock['last']
            assert len(starts)==len(ends)==4
            per_rank=[b-a for a,b in zip(starts,ends)]
            assert min(per_rank)>0
            wall=max(ends)-min(starts)
            count=int(row['events'])
            assert math.isclose(wall*1000/count,float(row['loop_ms']),abs_tol=1e-7)
            assert clock['events']==count and int(row['workers_per_process'])==clock['threads']
            assert all((root/row['audit']/name/f'w00{i}'/'audit.json').is_file() for i in range(4))
            pairs[job][name]=dict(job=job,audit=row['audit'],engine=name,first_engine=row['first_engine'],
                                  workers=clock['threads'],events=count,loop_ms=float(row['loop_ms']),
                                  outer_ms=float(row['outer_ms']),first_spread_s=max(starts)-min(starts),
                                  last_spread_s=max(ends)-min(ends),longest_process_loop_s=max(per_rank),
                                  shortest_process_loop_s=min(per_rank))
    for job,pair in pairs.items():
        assert set(pair)=={'external','native'}
        a,b=pair['native'],pair['external']
        assert all(a[k]==b[k] for k in ('audit','events','workers','first_engine'))
        for values in (a,b):
            yield values


if __name__=='__main__':
    base=Path(sys.argv[1])
    records=list(inspect(base))
    with (base/'regional-spans.csv').open('w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(records)
    for n in sorted({r['events'] for r in records}):
        for engine in ('native','external'):
            rows=[r for r in records if r['events']==n and r['engine']==engine]
            print(n,engine,len(rows),*(min((r[k],r['job']) for r in rows) for k in ['loop_ms','outer_ms']))
