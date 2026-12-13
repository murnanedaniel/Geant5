"""Adapt in-process G5_READOUT counts to the gate's file integrity checks.

Create a private view of the artifacts. Never write into the producing job's
directories. Use the event count logged by the actual readout callback.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
import check_outputs


def stage(root,folder,arm,pool_id,job,runs):
    source=root/f'chain-{job}'
    pool=root/f'pool-{pool_id}'
    view=folder/arm
    for worker,run in enumerate(runs):
        src=source/'g4'/f'run_{run}'
        cleaned=json.loads((src/'edm4hep.json').read_text())
        if arm=='production':
            log=pool/f'run_{run}/production/w000/log.txt'
        else:
            log=pool/arm/f'w{worker:03}/log.txt'
        window,=[line for line in log.open() if line.startswith('G5_READOUT window_ns=')]
        record={k:float(v) for k,v in (x.split('=',1) for x in window.split()[1:])}
        assert record['window_ns']==25 and record['lost_links']==0
        assert cleaned['identical'] and record['events']==cleaned.get('events_compared',len(cleaned.get('indices',[])))
        record.update(source=str(log),events=int(record['events']))
        raw=view/'g4'/f'run_{run}'
        raw.mkdir(parents=True)
        (raw/'ddsim.log').symlink_to(log)
        (raw/'edm4hep.root').symlink_to(src/'edm4hep.root')
        unit=view/'units'/str(run-1000)
        unit.mkdir(parents=True)
        (unit/'window.json').write_text(json.dumps(record,indent=2))
        for name in check_outputs.TABLES+['pandora_slices.json']:
            (unit/name).symlink_to(source/'reco/runs'/str(run-1000)/name)
    return ['--arm',f"{arm}:{view}/g4:{view}/units:{source}/summaries",
            '--logs',str(source/'results')]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('root',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('pool')
    ap.add_argument('chain')
    ap.add_argument('--reference',nargs=2,metavar=('POOL','CHAIN'))
    args=ap.parse_args()
    root=args.root.resolve()
    runs=[1000,1001,1002,1003] if args.reference else [1000,1002,1004,1006]
    events=32 if args.reference else 64
    cmd=['--events',str(events),'--runs',*map(str,runs)]
    if args.reference:
        cmd+=stage(root,args.out,'reference',*args.reference,runs)
    cmd+=stage(root,args.out,'screen' if args.reference else 'production',args.pool,args.chain,runs)
    # check_outputs accepts a single list of auxiliary log directories.
    logs=[]
    while '--logs' in cmd:
        at=cmd.index('--logs')
        logs.append(cmd[at+1])
        del cmd[at:at+2]
    return check_outputs.main(cmd+['--json',str(args.out/'report.json'),'--logs',*logs])


if __name__=='__main__':
    sys.exit(main())
