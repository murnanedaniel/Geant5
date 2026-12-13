"""Check bank-by-bank output consistency and independent worker clocks."""
import csv
import json
from pathlib import Path
import statistics
import sys

long_trials={'banks32','overlap32','lean32','coalesced32','only32','both32','reduced32','full32','fewer32','repeat32','rates32'}


def units_per_card(folder):
    # A resident experiment alternates output buffers but keeps one
    # physical input group per card. Count it once in coverage totals.
    return 1 if folder.name in long_trials or folder.name=='resident' else 2


def table(p):
    with p.open() as f:
        return list(csv.DictReader(f))

def calculate(folder):
    groups=table(folder/'rates.csv')
    banks=table(folder/'stream.csv')
    cases={(1,1),(1,5),(0,5)}
    def key(row):
        return tuple(int(row[x]) for x in ('hits','passes','rep'))
    if folder.name in long_trials:
        cases.add((1,20))
    assert len(groups)==6*len(cases) and {key(g) for g in groups}=={(x,y,j) for x,y in cases for j in range(-1,5)}
    units=units_per_card(folder)
    assert len(banks)==6*4*units*sum(n for _,n in cases)
    identifiers={}
    scored={}
    results={}
    for hits,passes in sorted(cases):
        warmed=[]
        latency=[]
        for j in range(-1,5):
            k=(hits,passes,j)
            g,=[g for g in groups if key(g)==k]
            times=[r for r in banks if key(r)==k]
            assert len(times)==4*units*passes
            assert {(int(r['rank']),int(r['index'])) for r in times}=={(i,t) for i in range(4) for t in range(units*passes)}
            ms=float(g['ms_per_event'])
            assert abs(ms*128*passes-float(g['wall_ms']))<1.e-6
            if j>=0:
                warmed.append(ms)
            for r in times:
                assert int(r['part'])==int(r['index'])%2
                bank=int(r['rank'])*units+int(r['part'])%units
                tracks=tuple(int(r[q]) for q in ['ends','returns','births'])
                assert min(tracks)>0 and identifiers.setdefault(bank,tracks)==tracks
                output=tuple(int(r[q]) for q in ['records','cells','hash'])
                if hits:
                    assert min(output)>0 and scored.setdefault(bank,output)==output
                else:
                    assert not any(output)
                elapsed=float(r['latency_ms'])
                assert 0<elapsed<10000 and elapsed<=float(g['wall_ms'])+0.1
                assert abs(elapsed-sum(float(r[x]) for x in ('upload','compute','sort','copy')))<0.05
                if j>=0:
                    latency.append(elapsed)
        results[f'hits{hits}_passes{passes}']=dict(median=statistics.median(warmed),low=min(warmed),high=max(warmed),
                                                    max_latency=max(latency),median_latency=statistics.median(latency))
    assert len(identifiers)==len(scored)==4*units
    assert sum(end+back-born for end,back,born in identifiers.values())==5181324
    results['contributions']=sum(x[0] for x in scored.values())
    results['cells']=sum(x[1] for x in scored.values())
    results['tracks']=sum(x[0] for x in identifiers.values())
    results['returns']=sum(x[1] for x in identifiers.values())
    return results

if __name__=='__main__':
    folder,dest=map(Path,sys.argv[1:])
    data=calculate(folder)
    dest.mkdir(exist_ok=True,parents=True)
    for name in ('assignment.csv','rates.csv','stream.csv','gpu.csv'):
        (dest/name).write_bytes((folder/name).read_bytes())
    (dest/'summary.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data,indent=2))
