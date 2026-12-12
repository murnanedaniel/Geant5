"""Extract the zero subset and retain the source and output digests."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import sys

import numpy as np

root,out=map(Path,sys.argv[1:])
record=np.dtype(dict(names=['boundary','path'],formats=['i4','f8'],offsets=[24,264],itemsize=288))


def select(i):
    name=str(i)+'.probe'
    original=root/'select-63090707'/name
    selected=out/name
    h=hashlib.sha256()
    with original.open('rb') as source, selected.open('xb') as target:
        while True:
            chunk=source.read(32768*288)
            if not chunk:
                break
            h.update(chunk)
            data=np.frombuffer(chunk,dtype=record)
            # Keep all bytes of the original record, including unnamed fields.
            keep=(data['boundary']==1)&(data['path']<1.e-9)
            target.write(data.view('V288')[keep].tobytes())
    return h.hexdigest(),original,hashlib.sha256(selected.read_bytes()).hexdigest(),selected


total=0
with ThreadPoolExecutor(16) as pool:
    for h,original,sha,path in pool.map(select,range(16)):
        print(h,'',original.relative_to(root))
        print(sha,'',path.relative_to(root))
        total+=path.stat().st_size//record.itemsize
assert total==987090,total
