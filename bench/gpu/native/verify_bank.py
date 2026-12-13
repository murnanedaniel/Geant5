"""Reconcile each completed recording before resuming interrupted file checks."""
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

from extend_bank import offsets, event


def digest(path):
    h=sha256()
    with path.open('rb') as f:
        for data in iter(lambda:f.read(16<<20),b''):
            h.update(data)
    return h.hexdigest()


def verify(base):
    bank=base/'p3-golden-63123871'
    assert digest(bank/'lib/libGeant5Bench.so')=='932595d65728d6fd901dd2374d78a1bd540ef7f09681e7efb80755ebc5ede429'
    assert digest(bank/'initial.bin')==digest(base/'p3-golden-63107126/initial.bin')
    check=json.loads((bank/'identical.json').read_text())
    assert check['identical'] and check['collections_compared']==37 and check['events_compared']==16
    records=list(csv.reader((bank/'events.csv').open()))
    assert [int(row[0]) for row in records]==list(range(5120))
    for j,run in enumerate((1032,1034,1036,1038)):
        work=bank/str(run)
        production=json.loads((work/'production.json').read_text())
        control=json.loads((base/f'pool-63109497/run_{run}/production.json').read_text())
        assert production['pool']['all_ok'] and production['input']['sha256']==control['input']['sha256']
        assert production['layout']['first_event']==0 and production['layout']['seed']==run
        log=(work/'production/w000/log.txt').read_text()
        assert 'G5_DDSIM_DONE rc=0' in log and 'deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' in log
        (a,b),=re.findall(r'roots_born=(\d+) roots_entered=(\d+)',log)
        assert int(a)+int(b)==sum(int(row[1]) for row in records[1280*j:1280*(j+1)])
    table=list(csv.DictReader((bank/'mapping.csv').open()))
    assert len(table)==5120
    prefix=base/'p3-golden-63119700/extended.bin'
    assert digest(prefix)=='4f419bd9eda0ee3746843832b5107a500890cd09ee09b4f959a006ba94f522dd'
    visited=set()
    with prefix.open('rb') as old, (bank/'roots.bin').open('rb') as raw, (bank/'extended.bin').open('rb') as dataset:
        initial,source,full=offsets(old,1024),offsets(raw,5120),offsets(dataset,5120)
        assert full[-1]==source[-1]==214806711 and full[:1025]==initial
        for i,row in enumerate(table):
            run,position=divmod(i%512,128)
            ordinal=position+128*(i//512)
            j=1280*run+ordinal
            assert j not in visited
            visited.add(j)
            n=int(records[j][1])
            assert n==source[j+1]-source[j]==full[i+1]-full[i]
            assert [int(row[k]) for k in ('stream','run','gen_event','roots')]==[i,1032+2*run,ordinal,n]
            data=event(raw,source,j)
            for k in range(4):
                assert data[k::80]==struct.pack('<i',j)[k:k+1]*n
                data[k::80]=struct.pack('<i',i)[k:k+1]*n
            assert data==event(dataset,full,i)
            if i<1024:
                assert data==event(old,initial,i)
    print('verified',len(visited),'events and',full[-1],'roots',flush=True)


if __name__=='__main__':
    base=Path(sys.argv[1])
    bank=base/'p3-golden-63123871'
    small=['initial.bin','roots.bin','events.csv','extended.bin','mapping.csv']
    large=sorted(f.relative_to(bank).as_posix() for pat in ('*/production/w000/edm4hep.root','*/production/w000/log.txt','*/tracks/tracks_*') for f in bank.glob(pat))
    assert len(large)>10
    with ThreadPoolExecutor(max_workers=20) as pool:
        audit=pool.submit(verify,base)
        jobs={k:pool.submit(digest,bank/k) for k in small+large}
        audit.result()
        for group,filename in ((small,'hashes.sha256'),(large,'large.sha256')):
            text=''.join(jobs[k].result()+'  '+k+'\n' for k in group)
            if filename=='hashes.sha256':
                part=(bank/filename).read_text()
                assert len(part.splitlines())>=3 and text.startswith(part)
            Path(filename).write_text(text)
            print(filename,sha256(text.encode()).hexdigest())
