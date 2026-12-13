"""Compare sorted Contribution fields. Distinguish identity from floating-point drift."""
import sys
from pathlib import Path
import numpy as np

root=Path(sys.argv[1])
layout=np.dtype([('event','u8'),('track','u8'),('parent','u8'),('root','u8'),('pdg','i4'),('creator','i4'),
                 ('step','u8'),('cell','u8'),('collection','i4'),('cx','f4'),('cy','f4'),('cz','f4'),
                 ('time','f4'),('energy','f4'),('x','f8'),('y','f8'),('z','f8')])
assert layout.itemsize==104
for i in [0,2]:
    a,b=[np.fromfile(root/str(k)/'hits.bin',layout) for k in (i,i+1)]
    print('pair',i,i+1,len(a),len(b))
    if len(a)!=len(b):
        continue
    for key in layout.names:
        u,v=a[key],b[key]
        floating=u.dtype.kind=='f'
        if floating:
            assert np.isfinite(u).all() and np.isfinite(v).all()
        bits='u'+str(u.itemsize)
        bad=np.flatnonzero(u.view(bits)!=v.view(bits))
        if len(bad):
            j=bad[0]
            change=np.abs(u[bad]-v[bad]).max() if floating else 'integer'
            print(key,len(bad),'max',change,'first',j,a['event'][j],a['track'][j],a['step'][j],repr(u[j]),repr(v[j]))
        else:
            print(key,0)
