"""Score verified photon schedules only. Freeze the population before each job."""
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys

from fresh_report import report, table


def signature(code):
    assert 0 <= code < 64
    return dict(program=code, cadence=(4,2,1,8)[code&3], threads=(128,96,64,160)[(code>>2)&3],
                grid=('fixed','one_wave','two_waves','narrow')[code>>4])


def propose(archive):
    kids = [dict(signature(0), parents=[])]
    seen = {r['program'] for r in archive} | {0}

    def add(code, parents):
        if code not in seen and len(kids)<7:
            kids.append(dict(signature(code), parents=parents))
            seen.add(code)

    if not archive:
        for code in (1,2,3,21,25,33):
            add(code,[0])
    else:
        accepted = [r for r in archive if r['accepted']]
        assert accepted
        parents = sorted(accepted, key=lambda r:-r['fitness'])
        parents = list(dict.fromkeys(x['program'] for x in parents))[:3]
        for left in parents:
            for right in parents:
                if left != right:
                    add((left&3)|(right&60),[left,right])
        for delta in (4,8,16,32,1,2,12,48):
            for left in parents:
                add(left^delta,[left])
    return kids


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def score(root, job, build, children):
    src = root / ('p3-series-'+job)
    assert (src/'roster').read_text().splitlines()==[build+':lane'+str(r['program']) for r in children]
    rows = []
    target = None
    for item in children:
        code = item['program']
        tag = 'lane'+str(code)
        folder = root / ('p3-scale-'+job+'-'+tag)
        rc = int((src/(tag+'.status')).read_text())
        if rc:
            assert code != 0
            rows.append(dict(item,job=job,accepted=False,rc=rc))
            continue
        log = (folder/'log').read_text()
        assert not re.search(r'differences [1-9]',log)
        calls = re.findall(r'lane_program code=(\d+) threads=(\d+) blocks=(\d+) active=(\d+) period=(\d+)',log)
        assert len(calls)==8 and len(set(calls))==1
        value, width, blocks, active, cadence = map(int,calls[0])
        assert (value,width,cadence)==(code,item['threads'],item['cadence'])
        assert blocks==(432,active*108,active*216,216)[code>>4]
        checks = re.findall(r'photon_verified rank=(\d+) part=(\d+) mode=2 flights=(\d+)',log)
        assert sorted((int(i),int(j)) for i,j,k in checks if int(k)>0)==[(i,j) for i in range(4) for j in range(5)]
        clocks = report(folder)
        outputs = {(r['rank'],r['index']):tuple(r[k] for k in ('ends','births','returns','cells','records','hash'))
                   for r in table(folder,'stream.csv')}
        identity = digest(folder/'assignment.csv'), outputs
        times = clocks['base',1][1:]
        median = statistics.median(times)
        if not code:
            target = identity
            reference = median
        assert identity==target, 'changed bank or digest'
        rows.append(dict(item,job=job,accepted=True,physics_pass=False,fitness=reference/median,
                         low=min(times),high=max(times),median=median,blocks=blocks,active=active,
                         rates=digest(folder/'rates.csv'),verification=digest(folder/'log')))
    return rows


if __name__=='__main__':
    folder, build, destination = sys.argv[1:4]
    archive = []
    children = propose(archive)
    for job in sys.argv[4:]:
        archive.extend(score(Path(folder),job,build,children))
        children = propose(archive)
    with Path(destination).open('x') as f:
        json.dump(dict(build=build,archive=archive,children=children),f,indent=2)
        f.write('\n')
    print('lane_series.sbatch',build,*(r['program'] for r in children))
