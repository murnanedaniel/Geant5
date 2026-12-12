"""A warm-up followed by three passes over fixed event pairs on each worker."""
from pathlib import Path
import hashlib
import sys

source, out = map(Path,sys.argv[1:])
header=[]
events=[]
with source.open() as stream:
    for line in stream:
        if line.startswith("E "):
            if len(events)==12:
                break
            events.append([])
        (events[-1] if events else header).append(line)
assert len(events)==12
with out.open("x") as dst:
    dst.writelines(header)
    for worker in range(4):
        order=[8+worker]+[2*worker,2*worker+1]*3
        print(worker,order)
        for index in order:
            dst.writelines(events[index])
    dst.write("HepMC::Asciiv3-END_EVENT_LISTING\n")
print("sha256",hashlib.sha256(out.read_bytes()).hexdigest())
