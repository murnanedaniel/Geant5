"""Verify a complete native production result before making the small public record."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys


def collect(root,simulation,comparison,first,count):
    pool=root/f'pool-{simulation}'
    gate=root/f'p3-gate-{comparison}'
    data=json.loads((gate/'gate.json').read_text())
    info=data['info']
    assert info['test_produced_by']==str(simulation) and info['reference_events']==102400
    assert info['paired'] and info['mode']=='equivalence' and info['threshold']==0.001
    assert info['test_events']==info['matched_events']==info['subset_events']==count*4
    assert info['quantities']==info['quantities_of_the_full_list']==66
    assert len(info['test_files_sha256'])==4 and len(info['reference_files_sha256'])==80
    files={}
    for line in (gate/'production.sha256').read_text().splitlines():
        digest,path=line.split('  ')
        assert len(bytes.fromhex(digest))==32 and path not in files
        files[path]=digest
    # The first campaign hashed reordered ROOT files separately.
    if comparison==63104136:
        other=Path('results/gpu-native-2026-12-13/63105524/large.sha256')
        assert sha256(other.read_bytes()).hexdigest()=='5eaeed18dba98256334e17b48b236fa44d9955feebb2aab83f0a3a5757f0bbb6'
        for line in other.read_text().splitlines():
            digest,path=line.split('  ')
            if path.startswith('p3-gate-63104136/g4/') and path.endswith('/edm4hep.root'):
                assert path not in files
                files[path]=digest
    required=set()
    workers=[]
    for run in range(first,first+8,2):
        source=pool/f'run_{run}'
        meta=json.loads((source/'production.json').read_text())
        assert meta['layout']['events_per_proc']==count and meta['layout']['seed']==run
        assert meta['pool']['all_ok'] and meta['layout']['first_event']==0
        dest=gate/f'g4/run_{run}'
        check=json.loads((dest/'edm4hep.json').read_text())
        assert check['identical'] and len(set(check['indices']))==len(check['events'])==count
        assert min(check['indices'])>=0 and max(check['indices'])<check['entries']
        assert check['collections']==37
        window=json.loads((gate/f'audit/window-{run}.json').read_text())
        assert not window['failures'] and window['totals']['events']==count
        stats=window['totals']
        assert stats['parents']==stats['daughters']
        hits=json.loads((gate/f'audit/hits-{run}.json').read_text())
        assert hits.pop('events')==count
        number=hits.pop('contributions')
        assert 0<number<=stats['contributions'] and not any(hits.values())
        folder=source.relative_to(root)/'production/w000'
        required.update(str(folder/f'contributions-{i}.bin') for i in range(count))
        required.update([str(folder/'log.txt'),str(folder/'edm4hep.root'),str(dest.relative_to(root)/'edm4hep.root')])
        workers.append(dict(run=run,input_sha256=meta['input']['sha256'],events=count,
                            entries=check['entries'],collections=check['collections'],native_deposits=number,
                            **{k:stats[k] for k in ['particles','cells','contributions','parents',
                                                   'links_with_checked_id','tracker_and_muon_hits','born_late']}))
    assert required==set(files) and len({w['input_sha256'] for w in workers})==4
    raw={r['quantity']:r for r in data['quantities']}
    with (gate/'verdicts.csv').open() as f:
        verdicts=list(csv.DictReader(f))
    with (gate/'uncertainties.csv').open() as f:
        uncertainties=list(csv.DictReader(f))
    assert len(verdicts)==len(uncertainties)==len(raw)==66
    for rows in [verdicts,uncertainties]:
        assert set(raw)=={r['quantity'] for r in rows}
    for row in uncertainties:
        q=raw[row['quantity']]
        assert abs(float(row['shift'])-q['rel_diff'])<1.e-12
        assert abs(float(row['standard_error'])-q['std_err'])<1.e-12
    decisions=Counter(r['verdict'] for r in verdicts)
    assert all(info[k]==decisions[k] for k in ('identical','pass','unresolved','fail'))
    assert all(raw[r['quantity']]['verdict']==r['verdict'] for r in verdicts)
    ready=decisions['identical']+decisions['pass']==66
    expected_exit=0 if ready else 1 if info['fail_stands_familywise'] else 4 if decisions['fail'] else 2
    assert int((gate/'verdict').read_text())==expected_exit
    return dict(simulation=simulation,comparison=comparison,equivalent=ready,verdicts=dict(decisions),
                resolved_at_zero_shift=info['resolvable'],
                power_at_least_90=info['pass_probability_at_least_0.9_at_zero_shift'],
                familywise_failures=[r['quantity'] for r in verdicts if int(r['stands'])],
                production_manifest=sha256((gate/'production.sha256').read_bytes()).hexdigest(),
                workers=workers)


if __name__=='__main__':
    root=Path(sys.argv[1])
    sim,gate,first,count=map(int,sys.argv[2:])
    print(json.dumps(collect(root,sim,gate,first,count),indent=2))
