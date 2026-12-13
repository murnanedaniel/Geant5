"""Reconstruct event coverage and compare costs after repacking all roots."""
import csv
import json
from pathlib import Path
import sys
from distinct_summary import summarize

def collect(directory,dest):
    stats={}
    partitions=[]
    event_counts=[]
    for name in ['ordered','balanced']:
        folder=directory/name
        out=dest/name
        out.mkdir(parents=True,exist_ok=True)
        report=summarize(folder,groups=2)
        lines=(folder/'log').read_text().splitlines()
        checks=[line.split() for line in lines if line.startswith('checked_event ')]
        assert len(checks)==128
        assert sorted(int(line[1]) for line in checks)==list(range(128))
        event_counts.append({int(line[1]):int(line[2]) for line in checks})
        assert sum(event_counts[-1].values())==report['counts']['records']
        memory=[int(x.split()[2]) for x in lines if x.startswith('resident ')]
        assert len(memory)==4 and max(memory)<32000000000
        report['max_setup_bytes']=max(memory)
        assignment,=[r.split() for r in lines if r.startswith('assignment_ms ')]
        report['assignment_ms']=float(assignment[1])
        report['assignment_and_pack_ms']=float(assignment[3])
        groups=list(csv.DictReader((folder/'assignment.csv').open()))
        assert len(groups)==128
        assert sum(int(row['roots']) for row in groups)==5181324
        assert sorted(int(row['event']) for row in groups)==list(range(128))
        for group in range(8):
            subset=[row for row in groups if int(row['group'])==group]
            assert len(subset)==16
            partitions.append(dict(variant=name,group=group,
                                   incident_mev=sum(float(row['incident_mev']) for row in subset),
                                   roots=sum(int(row['roots']) for row in subset)))
        for file in ['log','banks.csv','groups.csv','gpu.csv','assignment.csv']:
            (out/file).write_bytes((folder/file).read_bytes())
        stats[name]=report
    assert event_counts[0]==event_counts[1]
    assert stats['ordered']['counts']==stats['balanced']['counts']
    (dest/'summary.json').write_text(json.dumps(stats,indent=2)+'\n')
    with (dest/'groups.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,list(partitions[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(partitions)
    print(json.dumps(stats,indent=2))

if __name__=='__main__':
    collect(*map(Path,sys.argv[1:]))
