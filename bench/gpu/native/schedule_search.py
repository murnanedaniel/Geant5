"""Evolve only the runtime choices of the fixed, compiled GPU scheduler."""
from pathlib import Path
from itertools import combinations
import json
import random
import re
import sys


def env(program):
    assert 0<=program<1536
    branches=(program//128)%3
    cache=(program//384)%2
    async_return=program//768
    params=['G5_LIVE_GENES='+str(program%128)]
    if program==7:
        params.append('G5_VALIDATE_SAFETY=1')
    if branches:
        params.append('G5_BRANCH_MODE='+str(branches))
    if cache:
        params.append('G5_PERSIST_NODES=1')
    if async_return:
        params.append('G5_ASYNC_SERVICE=1')
    return ' '.join(params)


def read_batch(root,simulation,analysis):
    folder=root/f'p3-paired-{simulation}'
    checks=root/f'p3-edm-{analysis}'
    members=(folder/'population').read_text().splitlines()
    first,build,policy=members[0].split(':')
    assert policy=='e0'
    control=folder/first
    clock=control/'times.json'
    if str(simulation)=='63113473':
        assert int((control/'exit_code').read_text())==2 and not clock.exists()
        clock=checks/'recovered.json'
    baseline=json.loads(clock.read_text())
    ref=baseline['native']['ms_per_event']
    external=baseline['external']['ms_per_event']
    results=[]
    for m in members[1:]:
        name,other,code=m.split(':')
        assert build==other and re.fullmatch(r'e[0-9]+',code)
        flags=int(code[1:])
        where=folder/name
        row=dict(job=simulation,analysis=analysis,build=build,variant=flags,
                 control_ms=ref,external_ms=external,fitness=None,physics_pass=False)
        if int((checks/f'{name}.rejected').read_text())==0:
            signature=json.loads((checks/f'{name}.json').read_text())
            assert signature['events']==128
            assert (where/'inputs').read_bytes()==(control/'inputs').read_bytes()
            for i in range(4):
                r=json.loads((checks/name/f'edm-{i}.json').read_text())
                assert r['identical'] and r['events_compared']==32 and r['collections_compared']==37
                log=(where/f'native/w{i}.log').read_text()
                assert log.count(f'G5_LIVE_GENES bits={flags%128} ')==2
                assert f'G5_ASYNC_SERVICE enabled={flags//768}' in log
            row['ms']=signature['cost']['wall_ms']
            if flags!=7:
                row['fitness']=ref/row['ms']
            else:
                row['verification_only']=True
        results.append(row)
    for row in results:
        if row['variant']==7 and 'verification_only' not in row:
            raise ValueError('clearance verification did not pass')
    return results


def mutate(previous):
    # Start with single-path, combined and asynchronous settings.
    if not previous:
        return [dict(flags=n,parents=[0]) for n in (7,647,1415,807,154,735)]
    visited={r['variant'] for r in previous}
    valid=sorted([r for r in previous if r['fitness'] is not None],
                 key=lambda r:(-r['fitness'],r['variant']))
    if not valid:
        raise ValueError('no eligible parent')
    elite=[r['variant'] for r in valid[:3]]
    if valid[0]['fitness']<1:
        elite=[0]+elite[:2]
    seed=44119+len(visited)
    rng=random.Random(seed)
    candidates=[]
    def take(flags,parents):
        if flags and flags not in visited:
            visited.add(flags)
            candidates.append(dict(flags=flags,parents=parents,seed=seed))
    for i,j in combinations(elite,2):
        # Inherit charge scheduling from i and branch policy from j.
        take((i%128)+(j//128)*128,[i,j])
    edits=[(v,k) for v in elite for k in range(7)]
    rng.shuffle(edits)
    for v,k in edits:
        take(v^(1<<k),[v])
    for v in elite:
        take((v+768)%1536,[v])
        for path in range(3):
            take(v-128*((v//128)%3)+128*path,[v])
    return candidates[:6]


if __name__=='__main__':
    if sys.argv[1]=='env':
        print(env(int(sys.argv[2])))
    elif sys.argv[1]=='next':
        root,build,output=Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4])
        archive=[]
        for pair in sys.argv[5:]:
            archive.extend(read_batch(root,*pair.split('/')))
        assert all(r['build']==build for r in archive)
        children=mutate(archive)
        assert children
        out=dict(build=build,archive=archive,children=children)
        output.write_text(json.dumps(out,indent=2)+'\n')
        print(' '.join([f'parent:{build}:e0']+[f"v{c['flags']}:{build}:e{c['flags']}" for c in children]))
    else:
        raise ValueError('command')
