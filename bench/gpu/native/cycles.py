"""Tabulate event-loop user cycle samples by instruction and enclosing callback."""
from pathlib import Path
from collections import Counter
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'telemetry'))
from calltree import parse_perf_script

def group(symbol,dso):
    if 'libcuda' in dso or 'libnvidia' in dso or 'libcudart' in dso:
        return 'CUDA runtime and driver'
    if 'libG5Transport' in dso or 'odd::' in symbol:
        return 'host graph service'
    if 'shower::' in symbol:
        return 'native bridge'
    if 'Geant4Particle' in symbol or 'G5CaloTruth' in symbol or 'Geant4UserParticle' in symbol:
        return 'truth handling'
    if 'ROOT::' in symbol or 'TTree' in symbol or 'TBranch' in symbol or 'podio' in dso or 'libRIO' in dso:
        return 'output'
    if 'Stack' in symbol:
        return 'stack'
    if 'celeritas' in symbol or 'Celer' in dso or 'celeritas' in dso:
        return 'Celeritas host'
    if 'libGeant5Bench' in dso:
        return 'other Geant5'
    if 'libG4' in dso:
        return 'other Geant4'
    if 'dd4hep' in symbol or 'libDD' in dso:
        return 'other DD4hep'
    if 'malloc' in dso or 'malloc' in symbol or 'operator new' in symbol or 'operator delete' in symbol:
        return 'allocation'
    return 'other or unresolved'


def main(source):
    meta=json.loads(source.read_text())
    start,end=[round(meta[k]*1.e9) for k in ('first_begin_monotonic_s','last_end_monotonic_s')]
    top,groups,owners,dsos=Counter(),Counter(),Counter(),Counter()
    total=discarded=0
    for tid,stamp,stack in parse_perf_script(sys.stdin):
        if not start<=stamp<=end:
            discarded+=1
            continue
        total+=1
        frames=[(a.split('+0x')[0].replace('(anonymous namespace)','anonymous'),Path(b).name)
                for a,b in stack] or [('no frames','?')]
        sym,dso=frames[0]
        top[dso+' '+sym[:180]]+=1
        dsos[dso]+=1
        groups[group(sym,dso)]+=1
        lineage=[group(s,d) for s,d in frames]
        owner=next((k for k in ('host graph service','native bridge','Celeritas host','truth handling','stack')
                    if k in lineage),'other or unresolved')
        owners[owner]+=1
    assert total>1000 and sum(owners.values())==total and sum(groups.values())==total
    print(json.dumps(dict(total=total,discarded=discarded,groups=groups,owners=owners,
                          dsos=dsos,top=top.most_common(100)),indent=2))
if __name__=='__main__':
    main(Path(sys.argv[1]))
