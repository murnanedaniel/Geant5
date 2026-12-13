"""Check per-event device-to-step matching against the offline readback."""
from pathlib import Path
import csv
import json
import sys


def parse(log,expected_events):
    rows={}
    tags=['G5_LIVE','G5_MATCHED','G5_PARTIAL','G5_EMPTY']
    for line in log.open():
        present=[t for t in tags if t+' ' in line]
        if not present:
            continue
        tag,=present
        assert line.count(tag+' ')==1
        values=line.split(tag+' ',1)[1]
        data=dict(x.split('=',1) for x in values.split())
        event=int(data.pop('event'))
        fields=rows.setdefault(event,{})
        assert tag not in fields and 0<=event<expected_events
        fields[tag]=data
    assert len(rows)==expected_events
    for event,fields in sorted(rows.items()):
        assert set(fields)==set(tags)
        hit=int(fields['G5_MATCHED']['hits'])
        live=fields['G5_LIVE']
        assert 0<hit<=int(live['contributions'])<=int(live['sensitive'])
        assert event==(int(live['key'])&65535)
        assert int(live['roots'])+int(live['reentries'])==sum(int(live[x]) for x in ('ends','exits','resumed','returned'))
        assert int(live['fallback'])==int(live['returned'])
        assert float(live['max_residual'])<1.e-7 and float(live['sum_residual'])<1.e-2
        yield dict(key=int(live['key']),direct=hit,all_saved=int(live['contributions']),
                   omitted=int(fields['G5_EMPTY']['histories']),partial=int(fields['G5_PARTIAL']['flights']),
                   submitted_waves=int(live['launches']),max_queued=int(live['peak']),
                   peak_bytes=int(live['peak_bytes']),local_error=float(live['max_residual']),
                   batch_error_sum=float(live['sum_residual']),fallback=int(live['fallback']),
                   exits=int(live['exits']),reentries=int(live['reentries']),
                   nuclear=int(live['nuclear']),dropped=int(live['dropped']))

def collect(pool,audit,out):
    if (pool/'screen').is_dir():
        samples=[(pool/'screen'/f'w00{k}',audit/f'hits-{k}.json',32,53001+k) for k in range(4)]
    else:
        runs=sorted(int(p.name[4:]) for p in pool.glob("run_*"))
        assert runs in ([1016,1018,1020,1022],[1024,1026,1028,1030],[1032,1034,1036,1038],[1040,1042,1044,1046])
        samples=[(pool/f'run_{k}/production/w000',audit/'audit'/f'hits-{k}.json',128 if runs[0]==1040 else 256,k)
                 for k in runs]
    all_rows=[]
    for w,file,n,seed in samples:
        r=list(parse(w/'log.txt',n))
        recorded=json.loads(file.read_text())
        assert recorded.pop('events')==n
        assert recorded.pop('contributions')==sum(x['all_saved'] for x in r)
        assert not any(recorded.values())
        assert all(seed==x['key']>>16 for x in r)
        all_rows.extend(r)
    assert len({r['key'] for r in all_rows})==len(all_rows)
    out.mkdir(exist_ok=True,parents=True)
    with (out/'direct.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(all_rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(all_rows)
    totals=dict(events=len(all_rows))
    for k in all_rows[0]:
        if k=='key':
            continue
        aggregate=max if k in ('peak_bytes','max_queued','local_error') else sum
        totals[k]=aggregate(r[k] for r in all_rows)
    print(json.dumps(totals,indent=2))
    (out/'direct.json').write_text(json.dumps(totals,indent=2)+'\n')


if __name__=='__main__':
    collect(*map(Path,sys.argv[1:]))
