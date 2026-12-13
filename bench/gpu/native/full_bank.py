"""Keep the same stream IDs for each previous event and validate all new records."""
import csv
import hashlib
from pathlib import Path
import struct
import sys

from extend_bank import offsets, event


def convert(prefix, bank):
    with prefix.open('rb') as prior, bank.open('rb') as current, \
            open('extended.bin','xb') as dst, open('mapping.csv','x',newline='') as table:
        old=offsets(prior,1024)
        full=offsets(current,5120)
        header=[5120,0]
        dst.seek(8*5122)
        rows=csv.writer(table,lineterminator='\n')
        rows.writerow(['stream','run','gen_event','roots'])
        visited=set()
        digest=hashlib.sha256()
        for stream in range(5120):
            block, index=divmod(stream,512)
            source, position=divmod(index,128)
            ordinal=128*block+position
            origin=1280*source+ordinal
            assert 0<=origin<5120 and origin not in visited
            visited.add(origin)
            payload=event(current,full,origin)
            length=full[origin+1]-full[origin]
            # The first int32 is the only changing field. Preserve track
            # order and every bit of the other 76 bytes of all records.
            for byte, (before, after) in enumerate(zip(struct.pack('<i',origin),struct.pack('<i',stream))):
                assert payload[byte::80]==bytes([before])*length
                payload[byte::80]=bytes([after])*length
            if stream<1024:
                assert payload==event(prior,old,stream)
                digest.update(payload)
            header.append(header[-1]+length)
            dst.write(payload)
            rows.writerow([stream,1032+2*source,ordinal,length])
        assert len(visited)==5120 and header[1025]==old[-1]==43517772
        assert header[-1]==full[-1] and header[513]==21490865
        dst.seek(0)
        dst.write(struct.pack('<5122q',*header))
        print('checked prefix',old[-1],digest.hexdigest(),'total',header[-1],flush=True)


if __name__=='__main__':
    convert(*map(Path,sys.argv[1:]))
