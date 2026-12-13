"""Reduce warm wall times and CUDA event intervals, retaining partition skew."""
import csv
import json
import statistics
from pathlib import Path
import sys


def pairs(a):
    return {k:v for k,v in zip(a[::2],a[1::2])}


def read(folder,schedule=0):
    all_rows=[]
    for rank in range(4):
        rows={}
        inputs=0
        active=True
        for line in (folder/f'device-{rank}.log').read_text().splitlines():
            words=line.split()
            if not words:
                continue
            if words[0]=='schedule':
                active=int(words[1])==schedule
                continue
            if not active:
                continue
            if words[0]=='identity':
                assert words[-1]=='0'
            if words[0]=='rank':
                record=pairs(words)
                assert int(record['rank'])==rank
                inputs=int(record['raw_inputs'])
                memory=int(record['device_bytes'])
            if words[0] not in ('time','work','drain'):
                continue
            name,rep=words[:2]
            row=rows.setdefault(int(rep),dict(rank=rank,repeat=int(rep),inputs=inputs,device_bytes=memory))
            assert name not in row
            row[name]=1
            row.update(pairs(words[2:]))
        assert set(rows)==set(range(-1,5))
        for index,r in sorted(rows.items()):
            assert r['time']==r['work']==r['drain']==1 and r['failures']=='0'
            assert int(r['ends'])+int(r['back'])-int(r['vacancies'])==inputs+int(r['children'])
            assert abs(float(r['residual']))<1.e-8*float(r['initial'])
            assert int(r['back'])==sum(int(r[k]) for k in ('nuclear','vacancies','fallback','recoils','escaped'))
            for field in ('hash','hits','ends','back','charged','photon','planes','cells'):
                assert r[field]==rows[-1][field]
            all_rows.append({k:v for k,v in r.items() if k not in ('time','work','drain')})
    return all_rows


if __name__=='__main__':
    rows=read(Path(sys.argv[1]),int(sys.argv[3]) if len(sys.argv)>3 else 0)
    out=Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    with (out/'events.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader(); writer.writerows(rows)
    warm=[r for r in rows if r['repeat']>=0]
    first=[r for r in rows if r['repeat']==0]
    totals={k:sum(int(r[k]) for r in first) for k in ('inputs','hits','ends','back','charged','photon','planes','cells',
        'nuclear','vacancies','fallback','recoils','escaped','children','late','drop','bytes')}
    replicas=4 if all(r['inputs']==4*576530 for r in first) else 1
    copies=4 if all(r['inputs']==replicas*576530 for r in first) else 1
    if copies==4:
        assert all(len({r[k] for r in first})==1 for k in (*totals,'hash'))
        totals={k:v//copies for k,v in totals.items()}
    assert totals['inputs']==replicas*576530
    result={'job':Path(sys.argv[1]).name.split('-')[-1],'counts':totals,'copies':copies,'replicas':replicas}
    for k in ('upload','transport','score','download','wall','device'):
        get=lambda r:float(r[k]) if k!='device' else float(r['transport'])+float(r['score'])
        medians=[statistics.median(get(r) for r in warm if r['rank']==i) for i in range(4)]
        result[k]={'one':sum(medians)/(16*copies*replicas),'ideal':sum(medians)/(64*copies*replicas),'max_rank':max(medians)/(16*copies*replicas)}
    result['max_device_bytes']=max(r['device_bytes'] for r in rows)
    result['max_error']=max(float(r['local']) for r in rows)
    result['mean_waves']=statistics.mean(int(r['waves']) for r in first)
    print(json.dumps(result,indent=2))
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
