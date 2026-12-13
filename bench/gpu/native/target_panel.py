"""Count allocations, separating a fresh pass from recirculating the event set."""
import csv
import json
import statistics
import sys
from pathlib import Path


def panel(root):
    configurations = (
        ('refill','63120471','63122107-base','reference'),
        ('refill','63121287-base','63121287-base','trial'),
        ('refill','63122970','63122970','trial'),
        ('refill','63122107-base','63122107-base','trial'),
        ('compact photons','63121287-photonqueue','63121287-photonqueue','trial'),
        ('compact photons','63124729','63124729','trial'),
    )
    programs={}
    seen=set()
    prefix=None
    for name,arm,source,key in configurations:
        summary=json.loads((root/source/'against-63120471.json').read_text())
        item=summary[key]
        job=arm.split('-')[0]
        assert summary['same_receipts'] and not summary['changed']
        assert item['job']==arm and item['events']==1024 and item['groups']==40
        assert programs.setdefault(name,item['executable'])==item['executable']
        assert (name,job) not in seen
        seen.add((name,job))
        common=item['assignment'],item['mapping'],item['totals']
        if prefix is None:
            prefix=common
        assert prefix==common
        clocks={x['passes']:x for x in item['clocks']}
        assert set(clocks)=={1,4}
        for passes in (1,4):
            with (root/arm/'rates.csv').open() as f:
                data=[r for r in csv.DictReader(f) if int(r['passes'])==passes]
            assert [int(r['rep']) for r in data]==list(range(-1,5))
            times=[float(r['ms_per_event']) for r in data[1:]]
            for field,op in [('minimum',min),('median',statistics.median),('maximum',max)]:
                assert clocks[passes][field]==op(times)
            yield dict(job=job,arm=arm,program=name,gb=item['card_gb'],events=item['events'],
                       passes=passes,minimum=min(times),median=statistics.median(times),maximum=max(times),
                       trials_below=sum(x<=9.3 for x in times),met_cost=int(statistics.median(times)<=9.3),
                       physics_pass=0,digest=item['executable'])
    assert len(set(programs.values()))==2


if __name__=='__main__':
    root=Path(sys.argv[1])
    rows=list(panel(root))
    for passes in (1,4):
        selected=[r for r in rows if r['passes']==passes]
        print(passes,'passes across',len({r['job'] for r in selected}),'allocations')
        print('cost met',sorted({r['job'] for r in selected if r['met_cost']}))
    with (root/'target-panel.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
