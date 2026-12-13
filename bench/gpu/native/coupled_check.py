"""Compare only completed development outputs. Never feed this analysis to simulation."""
from pathlib import Path
import json
import re
import sys

import numpy as np

from draws import hits, vertices, policy, turn_counts
base = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(base / 'gpu/shower'))
sys.path.insert(0, str(base / 'gate'))
from readback import read
from bitwise import fingerprint


def first_subset(path):
    # The files may have arbitrary completion order.
    table = fingerprint(path)
    assert not table['duplicate_entries'] and len(table['collections']) == 37
    return {str(i): table['events'][str(i)] for i in range(32)}


def main(cpu, trial, stock, output):
    reference = cpu / 'record/production/w000/edm4hep.root'
    assert first_subset(reference) == json.loads((cpu / 'control.json').read_text())['events']
    ref = hits(reference)
    truth = vertices(cpu, 'record')
    ordinary = trial / 'ordinary/w000/edm4hep.root'
    assert first_subset(ordinary) == first_subset(stock / 'native/w000/edm4hep.root')
    results = {}
    linked = (trial/'link').exists()
    first = {}
    if linked:
        assert cpu.name == 'p3-draws-63122001' and policy(cpu) == 'every'
        assert (cpu/'attempts').read_text().strip() == '2048'
        baseline = json.loads((cpu/'draws.json').read_text())['consume']
        assert baseline['sd'] == 0 and baseline['shared_fraction'] == 1
        assert not any(baseline['differing_collections'].values())
    for arm in ('ordinary', 'independent', 'placebo' if linked else 'parents', 'consume'):
        w = trial / arm / 'w000'
        log = w / 'log.txt'
        text = log.read_text()
        assert 'G5_DDSIM_DONE rc=0 ' in text and 'lost_links=0' in text
        if arm == 'ordinary':
            assert 'G5_VERTEX ' not in text and 'G5_PRIMARY ' not in text
        else:
            signature = sorted(re.findall(r'G5_VERTEX event=(\d+) primaries=(\d+) hash=(\d+)', text))
            assert signature == truth
            if arm == 'independent':
                assert 'G5_PRIMARY ' not in text
            else:
                assert text.count('G5_PRIMARY ') == 32
                children = re.findall(r'G5_CHILDREN event=(\d+) turns=(\d+) shared=(\d+)', text)
                assert sorted(int(x[0]) for x in children) == list(range(32))
                if policy(cpu) == 'hosts' or linked:
                    entries = re.findall(r'G5_PRIMARY event=(\d+) rows=(\d+) mapped=(\d+) overflow=(\d+)', text)
                    assert sorted(int(x[0]) for x in entries) == list(range(32))
                    turn_counts(cpu, arm, text, entries, children, hybrid=output)
                elif (cpu / 'policy').exists():
                    blocks = re.findall(r'G5_BLOCKS event=(\d+) claimed=(\d+) collided=(\d+)', text)
                    assert sorted(int(x[0]) for x in blocks) == list(range(32))
                    used = {e: int(n) for e, n, _ in blocks}
                    for e, _, size in children:
                        assert 0 <= int(size) <= used[e]*32 <= (1 << 24)
                    assert bool(sum(used.values())) == (arm == 'consume')
                assert (sum(int(z) for _, _, z in children) > 0) == (arm in ('consume','placebo'))
        if linked:
            sampled = arm in ('placebo','consume')
            marks = re.findall(r'G5_LINK event=(\d+) proposals=(\d+) applied=(\d+) sent=(\d+) first=(-?\d+)',text)
            assert sorted(int(r[0]) for r in marks) == list(range(32))
            data = {}
            if sampled:
                pools = json.loads((output / (arm+'-coverage.json')).read_text())
            for r in marks:
                i, offered, applied, sent, index = map(int,r)
                assert sent == applied == (offered if arm=='consume' else 0)
                if sampled:
                    assert offered>0 and 5*(1<<24) <= index < 13*(1<<24) and index%16==0
                    assert first.setdefault(i,index)==index, 'first reservation before intervention differs'
                    p = pools[i]['pools'][3]
                    assert pools[i]['event']==i and offered<=min(p['turns'],p['claims'],p['draws'])
                else:
                    assert offered==0 and index==-1
                data[i] = dict(offered=offered,applied=applied)
            (output/(arm+'-link.json')).write_text(json.dumps(data,indent=2)+'\n')
            print(arm,'proposed',sum(x['offered'] for x in data.values()),
                  'applied',sum(x['applied'] for x in data.values()),flush=True)
        audit = json.loads((output / f'{arm}.json').read_text())
        assert audit['failures'] == [] and audit['totals']['events'] == 32
        receipt = read(w, bank=dict(events=32, seed=1032, log=log))
        assert all(not n for key, n in receipt.items() if key not in ['events', 'contributions'])
        records = hits(w / 'edm4hep.root')
        rows = [dict(event=i, reference=sum(a.values()), candidate=sum(b.values()), shared=sum((a & b).values()))
                for i, (a, b) in enumerate(zip(ref, records))]
        diff = [r['candidate'] - r['reference'] for r in rows]
        coverage = sum(r['shared'] for r in rows) / sum(r['reference'] for r in rows)
        results[arm] = dict(matched=receipt['contributions'], coverage=coverage,
                            sd=float(np.std(diff, ddof=1)), mean=float(np.mean(diff)), events=rows)
        print(arm, 'fraction', coverage, 'sd', results[arm]['sd'], 'mean', results[arm]['mean'], flush=True)
    (output / 'summary.json').write_text(json.dumps(results, indent=1)+'\n')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
