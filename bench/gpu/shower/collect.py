"""Reduce the final pool outputs and verify matched workload and timing keys.

Call in an analysis allocation with the directory containing the pool folders,
a new output directory, then the screen, profile, production and timing job IDs.
The SHA256 manifest contains paths relative to the first argument.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

from reduce import compare, emit_table, read_log, timing


def digest(file):
    sha=hashlib.sha256()
    with file.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):
            sha.update(block)
    return sha.hexdigest()


def manifest(root,files,dest):
    files=sorted(set(files))
    with ThreadPoolExecutor(8) as pool, dest.open('w') as output:
        for file,h in zip(files,pool.map(digest,files)):
            print(h,'',file.relative_to(root),file=output)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("screen")
    parser.add_argument("profile")
    parser.add_argument("production")
    parser.add_argument("timings",nargs=4)
    args=parser.parse_args()
    root,dest=args.root.resolve(),args.dest
    dest.mkdir(exist_ok=False)
    screen=root/('pool-'+args.screen)
    profile=root/('pool-'+args.profile)
    production=root/('pool-'+args.production)
    libraries=(screen/'libraries').read_text()
    for h,file in (line.split() for line in libraries.splitlines()):
        assert digest(Path(file))==h
    assert libraries==(production/'libraries').read_text()
    compare(profile,screen,dest)
    samples=[]
    keys=set()
    pci=set()
    for run in [1000,1002,1004,1006]:
        worker=production/f'run_{run}/production/w000'
        events,_,_,queues,device=read_log(worker/'log.txt')
        pci.add(device['pci'])
        assert len(events)==64
        for i in range(64):
            stats=events['G5_LIVE',i]
            assert stats['key']==65536*run+i and stats['key'] not in keys
            keys.add(stats['key'])
            assert stats['roots']+stats['reentries']==sum(stats[k] for k in ('ends','exits','returned','resumed'))
            q=queues['G5_QUEUE',i]
            assert len(q)==stats['launches'] and max(q)==stats['peak']
            samples.append(dict(run=run,event=i,**stats))
    assert len(pci)==4
    emit_table(dest/'production.csv',samples)
    previous={}
    summaries=[]
    for job in args.timings:
        path=root/('pool-'+job)
        assert libraries==(path/'libraries').read_text()
        records=dest/job
        records.mkdir()
        timing(path,records)
        summary=json.loads((records/'summary.json').read_text())
        summaries.append(summary)
        import csv
        with (records/'events.csv').open() as f:
            for row in csv.DictReader(f):
                key=int(float(row['key']))
                physics=tuple(row[k] for k in ('charged','photons','planes','secondary','dropped',
                    'roots','reentries','exits','ends','fallback','vacancies','deposit','drop_energy',
                    'late_energy','protected_late','rest_steps','steps_sent','launches','tail_launches'))
                if previous.setdefault(key,physics)!=physics:
                    raise ValueError(f'work differs in job {job}, key {key}')
    assert len(previous)==28 and len({(s['gpus'],s['output']) for s in summaries})==4
    emit_table(dest/'timing.csv',summaries)
    files=[root/'timing-input.hepmc3',root/'cpu-63085096/hep.json',root/'cpu-63085096/wentzel.bin',
           root/'align-63089643.out']
    files.extend(root.glob('geo-63090933/geometry.bin*'))
    files.extend(Path(line.split()[1]) for line in libraries.splitlines())
    for job in ['63091639',args.screen,args.profile,args.production,*args.timings]:
        path=root/('pool-'+job)
        for pattern in ['**/log.txt','**/bench.json','**/edm4hep.root','**/contributions-*.bin',
                        '**/input.hepmc3','**/settings','**/gpu.csv','*.json','**/production.json']:
            files.extend(path.glob(pattern))
    manifest(root,files,dest/'manifest.sha256')
    print('matched all 28 timing keys in four modes, including warmup')


if __name__=='__main__':
    main()
