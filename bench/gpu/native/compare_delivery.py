"""Compare entire receipts, grouping and binary identity across completed arms."""
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys

from bank_report import copy
from fresh_report import report, table


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def load(root, tag):
    source = root / ('p3-scale-'+tag)
    job, *names = tag.split('-')
    assert job.isdigit() and len(names)<=1
    info = subprocess.check_output(['sacct','-nXP','-j',job,'-o','JobID,State,ExitCode'],
                                   universal_newlines=True).strip().split('|')
    assert info[0]==job
    if names:
        name,=names
        assert re.fullmatch('[a-z0-9]+',name)
        folder=root/('p3-series-'+job)
        assert int((folder/(name+'.status')).read_text())==0
        outputs=folder/(name+'.out')
        assert (folder/(name+'.report')).stat().st_size
        assert info[1] in ('COMPLETED','RUNNING','FAILED')
    else:
        assert info[1:]==['COMPLETED','0:0']
        outputs=root/('p3-scale-'+job+'.out')
    out=outputs.read_text()
    binary,=re.findall(r'^([0-9a-f]{64})  measure$',out,re.M)
    assert sha(source/'measure')==binary
    boards=re.findall(r'^GPU (\d): NVIDIA A100-SXM4-(\d+)GB ',out,re.M)
    assert sorted(int(k) for k,c in boards)==list(range(4)) and len(set(c for k,c in boards))==1
    listed=set()
    for line in (source/'output.sha256').read_text().splitlines():
        digest, name = line.split()
        assert re.fullmatch(r'[a-z0-9_.]+',name) and name not in listed
        assert sha(source/name)==digest
        listed.add(name)
    assert {'rates.csv','assignment.csv','stream.csv','log'}<=listed
    text=(source/'log').read_text()
    assert not re.search('differences [1-9]',text)
    events=len(table(source,'assignment.csv'))
    arms=report(source)
    fields=('ends','returns','births','records','cells','hash')
    responses={}
    latency={}
    for row in table(source,'stream.csv'):
        key=(int(row['rank']),int(row['index']))
        data=tuple(int(row[v]) for v in fields)
        assert responses.setdefault(key,data)==data
        if int(row['rep'])>=0:
            latency[key]=max(latency.get(key,0.),float(row['latency_ms']))
    assert all(0<x<10000 for x in latency.values()) and latency.keys()==responses.keys()
    groups=set(responses)
    assert len(re.findall(r'^fresh_verified rank=',text,re.M))==4
    if 'photon_kernel mode=2 ' in text:
        visits=re.findall(r'photon_verified rank=(\d+) part=(\d+) mode=2 flights=(\d+)',text)
        assert sorted((int(i),int(j)) for i,j,n in visits if int(n)>0)==sorted(groups)
    if 'columns_verified rank=' in text:
        columns=re.findall(r'columns_verified rank=(\d+) part=(\d+)',text)
        assert sorted((int(i),int(j)) for i,j in columns)==sorted(groups)
    totals={k:sum(x[i] for x in responses.values()) for i,k in enumerate(fields[:-1])}
    population=[dict(schedule=s,passes=p,minimum=min(x[1:]),median=statistics.median(x[1:]),
                     maximum=max(x[1:])) for (s,p),x in arms.items()]
    return dict(job=tag,card_gb=int(boards[0][1]),events=events,groups=len(groups),
                executable=binary,assignment=sha(source/'assignment.csv'),
                mapping=sha(source/'mapping.csv') if (source/'mapping.csv').exists() else None,
                max_group_ms=max(latency.values()),clocks=population,totals=totals), responses


def compare(root,reference,trial,dest):
    original,a=load(root,reference)
    result,b=load(root,trial)
    for k in ('events','groups','assignment','mapping'):
        assert original[k]==result[k],k
    assert set(a)==set(b)
    changed=[dict(rank=i,index=j,prior=a[i,j],new=b[i,j]) for i,j in sorted(a) if a[i,j]!=b[i,j]]
    summary = dict(reference=original,trial=result,same_binary=original['executable']==result['executable'],
                   same_receipts=not changed,changed=changed)
    # A successful arm can be recorded while later arms of the allocation
    # are in flight. A comparison failure stays in the report.
    target=dest/trial
    for f in ('rates.csv','stream.csv','log','assignment.csv','output.sha256','mapping.csv','hashes.sha256'):
        p=root/('p3-scale-'+trial)/f
        if p.is_file():
            copy(p,target)
    path=target/('against-'+reference+'.json')
    doc=json.dumps(summary,indent=2)+'\n'
    if path.exists():
        assert path.read_text()==doc
    else:
        path.write_text(doc)
    print(trial,'same binary',summary['same_binary'],'different groups',len(changed),
          'max latency',result['max_group_ms'])


if __name__=='__main__':
    compare(Path(sys.argv[1]),sys.argv[2],sys.argv[3],Path(sys.argv[4]))
