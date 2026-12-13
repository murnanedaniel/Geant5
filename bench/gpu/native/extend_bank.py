"""Reorder full input events while retaining every original random stream in the prefix."""
import csv
from pathlib import Path
import struct
import sys


def offsets(file, count):
    header = struct.unpack(f'<{count+2}q', file.read(8*(count+2)))
    total, table = header[0], header[1:]
    assert total == count and table[0] == 0
    assert all(i < j for i, j in zip(table,table[1:]))
    assert file.seek(0, 2) == 8*(count+2)+80*table[-1]
    return table


def event(file, table, i):
    file.seek((len(table)+1)*8 + table[i]*80)
    data = bytearray(file.read((table[i+1]-table[i])*80))
    assert len(data) == 80*(table[i+1]-table[i])
    return data


def extend(previous, combined):
    with previous.open('rb') as old, combined.open('rb') as all_events, \
            open('extended.bin','xb') as out, open('mapping.csv','x') as info:
        small, full = offsets(old,512), offsets(all_events,1024)
        header = [1024, 0]
        out.seek(1026*8)
        seen = set()
        rows = csv.writer(info,lineterminator='\n')
        rows.writerow(['stream', 'run', 'gen_event', 'roots'])
        for stream in range(1024):
            run, local = divmod(stream%512,128)
            index = local+128*(stream//512)
            source = 256*run+index
            assert source not in seen
            seen.add(source)
            data = event(all_events,full,source)
            prior = struct.pack('<i',source)
            now = struct.pack('<i',stream)
            for offset in range(0,len(data),80):
                assert data[offset:offset+4] == prior
                data[offset:offset+4] = now
            if stream<512:
                assert data == event(old,small,stream)
            count = len(data)//80
            header.append(header[-1]+count)
            rows.writerow([stream,1032+2*run,index,count])
            out.write(data)
        assert seen == set(range(1024)) and header[513] == small[-1] and header[-1] == full[-1]
        out.seek(0)
        out.write(struct.pack('<1026q',*header))
        print('Verified common inputs',small[-1],'total roots',full[-1])


if __name__=='__main__':
    extend(*map(Path,sys.argv[1:]))
