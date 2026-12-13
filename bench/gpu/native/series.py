"""Check that resident trials processed identical input groups and compare the clocks."""
from pathlib import Path
import csv
import json
import sys

series=[
    (63110285,'banks32','Encoded transfer'),
    (63110285,'overlap32','Concurrent species'),
    (63111275,'coalesced32','Raw input and tiled queues'),
    (63111275,'only32','Encoded-only stores'),
    (63111467,'full32','Concurrent, combined and cached'),
    (63111467,'fewer32','Also reduced queries'),
]


def compare(root):
    def groups(folder):
        with (folder/'assignment.csv').open() as f:
            assignments={int(r['event']):(int(r['group'])//2,int(r['roots']),float(r['incident_mev']))
                         for r in csv.DictReader(f)}
        assert set(assignments)==set(range(128)) and sum(r[1] for r in assignments.values())==5181324
        assert [sum(part==i for part,_,_ in assignments.values()) for i in range(4)]==[32]*4
        return assignments
    rows=[]
    ref=signatures=None
    for job,name,design in series:
        parent=root/str(job)
        if not (parent/'summary.json').exists():
            continue
        data=json.loads((parent/'summary.json').read_text())[name]
        row=dict(job=job,layout=name,design=design,record_checks=data['keyed_checks'],
                 changed=data['differences'],preflight_ok=int(data['accepted']))
        rows.append(row)
        if not data['accepted']:
            continue
        folder=parent/name
        current=groups(folder)
        if ref is None:
            ref=current
        assert current==ref
        by_rank={}
        with (folder/'stream.csv').open() as f:
            for r in csv.DictReader(f):
                if r['hits']!='1':
                    continue
                report=tuple(r[k] for k in ['ends','returns','births','records','cells','hash'])
                assert report==by_rank.setdefault(r['rank'],report)
        assert len(by_rank)==4
        if signatures is None:
            signatures=by_rank
        # A digest is only a cross-build diagnostic. The hard comparison
        # is the keyed preflight inside the specific binary.
        row['matching_partition_digests']=sum(v==signatures[k] for k,v in by_rank.items())
        for n in (1,5,20):
            r=data[f'hits1_passes{n}']
            row[f'pass{n}_ms']=r['median']
        long=data['hits1_passes20']
        row.update(no_hits_pass5_ms=data['hits0_passes5']['median'],low20_ms=long['low'],high20_ms=long['high'],
                   latency20_ms=long['max_latency'],allocated=data['allocated'])
    if not any(r['preflight_ok'] for r in rows):
        raise ValueError('no completed control')
    with (root/'resident.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(max(rows,key=len)),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    compare(Path(sys.argv[1]))
