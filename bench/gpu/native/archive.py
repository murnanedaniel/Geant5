"""Record handwritten schedule variants and the hard checks in the device sweeps."""
import csv
import json
from pathlib import Path
import re
import sys

# The parent is a design choice from a prior run. The reference for every
# bit comparison is always schedule zero in the same binary.
families=[
 (63104020,63104011,'','one step|tail 16|four steps'),
 (63104279,63104278,'63104020/2','sixteen events|depth 16|depth 64|depth 16 smaller grids'),
 (63104334,63104333,'63104020/2','four steps|layer search|defer 4096|defer 32768'),
 (63104446,63104444,'63104334/3','sixteen events|resume|resume and tallies|also depth 16'),
 (63104491,63104489,'63104446/2','control rebuild|charged leaf|depth 2|depth 1|depth 2 split'),
 (63104641,63104640,'63104491/3','unbuffered|8192|32768|131072|32768 tail 16|32768 tail 64'),
 (63104662,63104661,'63104491/3','original|photon direction|photon energy|charged energy|combined'),
 (63104718,63104717,'63104641/3','original|safety|separate navigation|both'),
 (63104728,63104727,'63104641/3','original|grid|cache|both'),
 (63104758,63104754,'63104641/3','64 events|larger batch|small blocks|both'),
 (63104775,63104773,'63104718/3','copy|append|append 262144|append 524288')]

def table(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def collect(root,results,dest):
    rows=[]
    asm=[]
    for job,build,parent,names in families:
        base=root/f'build-{build}'
        version,dependency=(base/'version').read_text().splitlines()
        names=names.split('|')
        raw=[(root/f'p3-loop-{job}/device-{i}.log').read_text() for i in range(4)]
        for mode,name in enumerate(names):
            folder=results/str(job)/('mode-'+str(mode) if job==63104020 else 's'+str(mode))
            r=json.loads((folder/'summary.json').read_text())
            assert r['job']==str(job) and len(version)==len(dependency)==40
            for log in raw:
                block=log.split('schedule '+str(mode)+'\n')[1].split('schedule ')[0]
                checks=[s for s in block.splitlines() if s.startswith('identity ')]
                assert len(checks)==2 and all(s.endswith('differences 0') for s in checks)
                assert block.count('time ')==6
            key=f'{job}/{mode}'
            rows.append(dict(key=key,parent=parent if not mode else f'{job}/0',variant=name,
                             comparison=f'{job}/0',build=build,revision=version,hepem=dependency,
                             comparisons=8,changed=0,events_per_card=16*r.get('replicas',1) if r.get('copies')==4 else 4,
                             ideal_device_ms=r['device']['ideal'],slowest_wall_ms=r['wall']['max_rank'],
                             physics_pass=0))
        log=(base/'cuda.log').read_text()
        for block in log.split("Compiling entry function '")[1:]:
            name=block.split("'")[0]
            if not name.startswith('_ZN3odd'):
                continue
            m=re.search(r'(\d+) bytes stack frame, (\d+) bytes spill stores, (\d+) bytes spill loads',block)
            regs=re.search(r'Used (\d+) registers',block)
            assert m and regs,name
            asm.append(dict(build=build,kernel=name,registers=regs[1],stack=m[1],spill_store=m[2],spill_load=m[3]))
    dest.mkdir(exist_ok=True,parents=True)
    table(dest/'variants.csv',rows)
    table(dest/'ptxas.csv',asm)
    print('variants',len(rows),'kernel records',len(asm))

if __name__=='__main__':
    collect(*map(Path,sys.argv[1:]))
