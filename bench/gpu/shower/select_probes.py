"""Read the original step A pairing once and retain the two diagnostic samples."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np

root, out = map(Path, sys.argv[1:])
source = root / 'cpu-63087865/record'
gpu = root / 'gate-63089039'
inputs = np.dtype(dict(names=['key', 'pdg', 'volume', 'boundary', 'rest', 'energy', 'safety', 'mfp'],
                       formats=['3i4','i4','i4','i4','i4','f8','f8','5f8'],
                       offsets=[0,12,16,24,28,88,96,176],itemsize=248))
ref = np.dtype('3i4,i4,f8,f8')
response = np.dtype(dict(names=['key','path'],formats=['3i4','f8'],offsets=[0,96],itemsize=120))
place = np.dtype(dict(names=['couple'],formats=['i4'],offsets=[132],itemsize=280))
keep = np.dtype([('bytes','V248'),('ion','f8'),('brem','f8'),('cpu','f8'),('gpu','f8'),
                 ('index','u4'),('next','i4')])
assert keep.itemsize == 288
mapping = [line.split() for line in (root/'align-63089643.out').read_text().splitlines()]
assert ['63087865','charged','287650722','remapped','0'] in mapping
w, = [int(r[2]) for r in mapping if r[:2]==['63087865','TungstenDens24']]
assert w == 15


def select(j):
    name = str(j)
    s = np.memmap(source/(name+'.input'),dtype=inputs,mode='r')
    c = np.memmap(source/(name+'.ref'),dtype=ref,mode='r')
    y = np.memmap(gpu/(name+'.gpu'),dtype=response,mode='r')
    p = np.memmap(source/(name+'.places'),dtype=place,mode='r')
    assert len(s) == len(c) == len(y)
    counts = np.zeros(4,dtype='i8')
    with (out/(name+'.probe')).open('wb') as f:
        for start in range(0,len(s),262144):
            sl = slice(start,start+262144)
            x = s[sl]
            assert np.array_equal(x['key'], c['f0'][sl]) and np.array_equal(x['key'], y['key'][sl])
            edge = (x['rest']==0) & (x['boundary']==1)
            tungsten = ((x['pdg']==11) & (x['energy']>=1) & (x['energy']<10) &
                        (x['boundary']==0) & (x['safety']>=0.001) & (x['safety']<0.1) &
                        (p['couple'][x['volume']]==w))
            ix = np.flatnonzero(edge|tungsten)+start
            k = np.minimum(ix+1,len(s)-1)
            a = s['key'][ix].copy()
            a[:,2] += 1
            same = np.all(a==s['key'][k],axis=1)
            records = np.empty(len(ix),dtype=keep)
            records['bytes'] = s.view('V248')[ix]
            records['ion'] = np.where(same,s['mfp'][k,0],-1.)
            records['brem'] = np.where(same,s['mfp'][k,1],-1.)
            records['cpu'] = np.where(s['boundary'][ix],c['f2'][ix],c['f3'][ix])
            records['gpu'] = y['path'][ix]
            records['index'] = ix
            records['next'] = np.where(same,s['volume'][k],-1)
            records.tofile(f)
            counts += [len(x),edge.sum(),(edge & (c['f2'][sl]<1e-9)).sum(),tungsten.sum()]
    print(j,*counts,flush=True)
    return counts


with ThreadPoolExecutor(16) as pool:
    total = np.sum(list(pool.map(select,range(16))),axis=0)
print('all boundary zero tungsten',*total)
assert tuple(total)==(287650722,44436333,987090,14272554)
