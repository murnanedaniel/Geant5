"""Check coverage of launches and report pre-drop and callback-level daughter counts."""
from pathlib import Path
import csv
import json
import sys


def load(path):
    with path.open() as stream:
        return {(int(r['worker']),int(r['local_id'])):{k:float(v) for k,v in r.items()}
                for r in csv.DictReader(stream)}


def check(folder):
    cpu,observed,device=[load(folder/(name+'.csv')) for name in ('profile','screen','dispatch')]
    assert len(cpu)==128 and cpu.keys()==observed.keys()==device.keys()
    rows=[]
    for key,s in device.items():
        c,g=cpu[key],observed[key]
        accepted=s['charged']+s['photons']+s['planes']
        assert accepted+s['fallback']==s['steps_sent']
        assert s['ends']+s['exits']+s['returned']+s['resumed']==s['roots']+s['reentries']
        assert s['returned']==s['fallback']
        assert s['peak']<=131072 and s['max_residual']<1.e-9
        rows.append(dict(worker=key[0],event=key[1],cpu=c['secondary'],
                         hybrid_callback=g['secondary'],early_drop=s['dropped'],
                         hybrid_before_drop=g['secondary']+s['dropped'],
                         cpu_charged=c['charged'],cpu_photons=c['photons'],
                         hybrid_host_charged=g['charged']-s['charged'],
                         hybrid_host_photons=g['photons']-s['photons']))
    with (folder/'secondaries.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    totals={k:sum(r[k] for r in device.values()) for k in next(iter(device.values())) if k not in ('key','worker','local_id')}
    stats={k:sum(r[k] for r in rows)/len(rows) for k in rows[0] if k not in ('worker','event')}
    for k in ('peak','max_residual','peak_bytes'):
        totals[k]=max(r[k] for r in device.values())
    stats['before_drop_ratio']=stats['hybrid_before_drop']/stats['cpu']
    out=dict(events=len(rows),mean=stats,dispatch=totals)
    (folder/'balance.json').write_text(json.dumps(out,indent=2)+'\n')
    print('disposition verified',len(rows),'ratio before drop',stats['before_drop_ratio'])


if __name__=='__main__':
    check(Path(sys.argv[1]))
