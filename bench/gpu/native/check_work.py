"""Audit the device queue, identities and per-batch energy checks."""
import csv
import json
from pathlib import Path
import sys

pool,out=map(Path,sys.argv[1:])
rows=list(csv.DictReader((out/'dispatch.csv').open()))
assert len(rows)==128 and len(set(r['key'] for r in rows))==128
for r in rows:
    assert int(float(r['worker'])) in range(4)
    assert float(r['peak_bytes'])<32e9 and 0<float(r['peak'])<524288
    assert float(r['max_residual'])<1e-7
    assert float(r['dropped'])>0 and float(r['borrowed'])>0 and float(r['rest_returned'])>0
    assert float(r['sum_residual'])<1e-2
totals={k:sum(float(r[k]) for r in rows) for k in [
    'charged','photons','planes','roots','reentries','secondary','dropped','ends','exits',
    'returned','resumed','fallback','nuclear','contributions','sensitive','drop_energy',
    'borrowed','rest_returned','sum_residual','launches','tail_launches']}
for k in ('peak_bytes','peak','max_residual'):
    totals[k]=max(float(r[k]) for r in rows)
for tag in ['G5_PARTIAL','G5_EMPTY']:
    lines=[]
    for f in (pool/'screen').glob('w00?/log.txt'):
        lines.extend(int(line.split('=')[-1]) for line in f.open() if line.startswith(tag+' '))
    assert len(lines)==128
    totals[tag]=sum(lines)
assert totals['G5_EMPTY']==0
assert totals['roots']+totals['reentries']==sum(totals[k] for k in ('ends','exits','returned','resumed'))
print(json.dumps(totals,indent=2))
(out/'totals.json').write_text(json.dumps(totals,indent=2)+'\n')
