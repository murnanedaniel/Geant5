"""Assemble a complete, cross-checked native physics record from finished jobs."""
import csv
import json
from pathlib import Path
import subprocess
import sys

from decision import collect as decision
from direct_summary import collect as contributions
from intervals import generate


def harvest(root,simulation,comparison,first,dest):
    src=root/f'p3-gate-{comparison}'
    audit=src/'audit'
    pool=root/f'pool-{simulation}'
    count=128 if first==1040 else 256
    data=decision(root,simulation,comparison,first,count)
    assert len(data['workers'])==4
    out=dest/str(comparison)
    out.mkdir(parents=True,exist_ok=False)

    def save(p):
        n=p.stat().st_size
        assert 0<n<=1000000 and not (out/p.name).exists()
        (out/p.name).write_bytes(p.read_bytes())

    def run(name,*args):
        subprocess.check_call([sys.executable,'-B',str(Path(__file__).with_name(name)),
                               *map(str,args)])

    for name in ('gate.json','uncertainties.csv','verdicts.csv','production.sha256','verdict'):
        save(src/name)
    for row in data['workers']:
        for tag in ('window','hits'):
            save(audit/f"{tag}-{row['run']}.json")
    stages={}
    for stage in ('digi','pandora','tables'):
        record=json.loads((src/'results'/f'{stage}_gnative.json').read_text())
        assert int(record['slurm_job_id'])==comparison
        assert record['units_ok']==4 and record['events_total']==4*count
        assert {v['unit'] for v in record['per_unit']}==set(range(first-1000,first-992,2))
        assert all(v['rc']==v.get('rc_container',0)==0 for v in record['per_unit'])
        stages[stage]={k:record[k] for k in ('slurm_job_id','git_commit','cml_commit','date_utc',
                                              'units_ok','events_per_unit','events_total')}
    (out/'reconstruction.json').write_text(json.dumps(stages,indent=2)+'\n')
    contributions(pool,src,out)
    run('live_summary.py',pool,audit,out)
    run('power.py',out/'gate.json',out/'projection.csv')
    run('pair_budget.py',out)
    live=json.loads((out/'live.json').read_text())
    direct=json.loads((out/'direct.json').read_text())
    assert live['events']==direct['events']==4*count
    assert live['contributions']==direct['all_saved']==sum(w['native_deposits'] for w in data['workers'])
    assert direct['direct']<=direct['all_saved'] and direct['peak_bytes']<32000000000
    for key in ('exits','fallback','reentries','nuclear'):
        assert live[key]==direct[key]
    with (out/'live.csv').open() as f:
        actual={int(r['key']) for r in csv.DictReader(f)}
    expected={65536*w['run']+i for w in data['workers'] for i in range(w['events'])}
    assert actual==expected
    (out/'decision.json').write_text(json.dumps(data,indent=2)+'\n')
    figure="gpu_native_resume.svg" if first==1040 else "gpu_native_gate.svg"
    generate(out,str(comparison),Path("docs/benchmarks/img")/figure)
    assert all(p.stat().st_size<=1000000 for p in out.iterdir())
    print('complete independent record',out,'accepted',data['equivalent'])


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('validation requires assertions')
    root,simulation,comparison,first,dest=sys.argv[1:]
    harvest(Path(root),int(simulation),int(comparison),int(first),Path(dest))
