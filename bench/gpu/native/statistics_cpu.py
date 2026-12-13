"""Paired optical-exposure and geometric-path diagnostics."""
from pathlib import Path
import sys
import csv
import math
import statistics
from collections import defaultdict,Counter

records=defaultdict(lambda:[Counter() for _ in range(16)])
for r in csv.DictReader(Path(sys.argv[1]).open()):
    values={k:float(v) for k,v in r.items() if k not in ('event','material','kind','band')}
    for key in ('all','kind_'+r['kind'],'mat_'+r['material'],'band_'+r['band'],
                'kind_{}_mat_{}'.format(r['kind'],r['material'])):
        records[key][int(r['event'])].update(values)


def ratio(x,y):
    if not sum(y):
        return None,None
    r=sum(x)/sum(y)
    return (r-1)*100,200*statistics.stdev([t-r*v for t,v in zip(x,y)])/(4*statistics.mean(y))


writer=csv.writer(sys.stdout,lineterminator='\n')
writer.writerow(['sample','count','wrong_material','missing_end','skipped','depth_pct','depth_two_se','length_pct','length_two_se'])
for k,events in sorted(records.items()):
    def values(field):
        return [entry[field] for entry in events]
    writer.writerow([k,*[int(sum(values(f))) for f in ('n','wrong','shorter','skips')],
                     *ratio(values('depth'),values('interactions')),*ratio(values('expected'),values('path'))])
