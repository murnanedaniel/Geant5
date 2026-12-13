"""Reduce a four-partition run. Each input file corresponds to one event."""
from pathlib import Path
import sys,statistics,csv
folder=Path(sys.argv[1])
total=steps=direct=host=early=0
kernels=[]
flight=[]
for i in range(4):
    sample=[]
    work=[]
    for line in (folder/f'device-{i}.log').read_text().splitlines():
        a=line.split()
        if not a:
            continue
        if a[0]=='rank':
            d=dict(zip(a[::2],a[1::2]))
            assert d['invalid']==d['bad_rates']==d['bad_crossings']=='0'
            assert d['rays']==d['covered']
            total+=int(d['rays'])
            steps+=int(d['steps'])
            direct+=int(d['direct'])
        if a[0]=='bin' and a[1]=='8':
            host+=int(a[3])
        if a[0]=='bin' and a[1]=='7':
            early+=int(a[3])
        if a[0]=='timing' and int(a[1])>=0 and (len(a)==8 or a[7]==(sys.argv[2] if len(sys.argv)>2 else '0')):
            sample.append(float(a[-1]))
            work.append(float(a[5]))
    assert len(sample)==7
    kernels.append(statistics.median(sample))
    flight.append(statistics.median(work))
assert total==11340140
print('flights',total,'steps',steps,'direct',direct,'handback',host,'late',early)
print('partition medians',kernels)
print('device ms/event',sum(kernels)/16,'flight',sum(flight)/16,'ideal ms/event',sum(kernels)/64,'max partition/event',max(kernels)/16)
print('million flights/s',total/sum(kernels)/1000,'million transport updates/s',steps/sum(kernels)/1000)
