"""Convert fixed-input diagnostics and the original clocks to audit tables."""
import csv
from pathlib import Path
import json
import sys
from statistics import median


def compare(dest):
    with (dest/'timing.csv').open() as stream:
        rows={(int(r['gpus']),r['output']=='True'):r for r in csv.DictReader(stream)}
    assert len(rows)==4
    for enabled in (True,False):
        one,four=rows[1,enabled],rows[4,enabled]
        for key in ['pool_ms','elapsed_ms','outer_wall_ms','monitor_steady_ms']:
            print('speedup',enabled,key,float(one[key])/float(four[key]))
    for (gpus,enabled),row in rows.items():
        with (dest/row['job']/'events.csv').open() as stream:
            runs=[r for r in csv.DictReader(stream) if int(r['repeat'])>=0]
        assert len(runs)==24
        assert max(float(r['latency_ms']) for r in runs)==float(row['latency_max_ms'])
        assert sum(int(float(r['launches'])) for r in runs)==int(float(row['launches']))
        with (dest/row['job']/'repeats.csv').open() as stream:
            trials=list(csv.DictReader(stream))
        assert len(trials)==3
        for field in ('kernel_ms','exchange_ms','drain_ms','sum_ms','tail_ms','elapsed_ms'):
            assert median(float(r[field]) for r in trials)==float(row[field])
        print(row['job'],gpus,enabled,'peak',row['peak_mib'],'MiB',
              'max',row['latency_max_ms'],'ms','mean utilization',row['utilization_mean'])
    for gpus in (1,4):
        for key in ['kernel_ms','exchange_ms','drain_ms','pool_ms']:
            with_hits,without=[float(rows[gpus,score][key]) for score in (True,False)]
            print('cost ratio',gpus,key,with_hits/without)
    job=rows[4,True]['job']
    record=json.loads((dest/job/'summary.json').read_text())
    print('service versus bands',[(limit,record['balanced_kernel_ms']/limit) for limit in (9.3,4.8)])


if __name__=='__main__':
    compare(Path(sys.argv[1]))
