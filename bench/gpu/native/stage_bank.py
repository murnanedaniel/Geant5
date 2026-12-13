"""Stage repeated copies in local GPU-node memory without rewriting particle bytes."""
from pathlib import Path
import hashlib
import struct
import sys

source,target=map(Path,sys.argv[1:])
data=source.read_bytes()
manifest=source.parent/'hashes.sha256'
expected,=[s.split()[0] for s in manifest.read_text().splitlines() if s.split()[1]==source.name]
assert hashlib.sha256(data).hexdigest()==expected
n,*offset=struct.unpack_from('<18q',data)
assert n==16 and offset[0]==0 and 144+offset[-1]*80==len(data)
pieces=[memoryview(data)[144+80*a:144+80*b] for a,b in zip(offset,offset[1:])]
order=[r*4+j for r in range(4) for block in range(6) for j in range(4)]
edges=[0]
for j in order:
    edges.append(edges[-1]+len(pieces[j])//80)
with target.open('xb') as writer:
    writer.write(struct.pack('<98q',len(order),*edges))
    for j in order:
        writer.write(pieces[j])
with target.open('rb') as f:
    f.seek(98*8)
    for j in order:
        assert f.read(len(pieces[j]))==pieces[j]
    assert not f.read(1)
print('verified',len(order),'events,',edges[-1],'roots')
