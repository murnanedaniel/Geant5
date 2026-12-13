"""A hard check on the records used to score each host program."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

from engine_cost import measure


def signatures(folder, per=32):
    keys='roots reentries exits ends late fallback nuclear vacancies charged photons planes secondary sensitive contributions resumed returned cells'.split()
    work={}
    bins=Counter()
    counts=Counter()
    for rank in range(4):
        lines=(folder/'native'/f'w{rank}.log').read_text().splitlines()
        for line in lines:
            if 'G5_LIVE ' in line:
                row=dict(x.split('=',1) for x in line.split('G5_LIVE ',1)[1].split())
                key=int(row['key'])
                assert key not in work and key>>16==43101+rank
                assert int(row['event'])==key%65536 and float(row['max_residual'])<1.e-7
                work[key]=tuple(int(row[k]) for k in keys)
            match=re.search(r'G5_(DRAW|PROCESS) (\d+) (-?\d+) (\d+)(?: (\d+))?',line)
            if match:
                g=match.groups()
                bins[rank,g[0],int(g[1]),int(g[2]),int(g[3]) if g[0]=='DRAW' else None]+=int(g[4] if g[0]=='DRAW' else g[3])
            match=re.search(r'G5_RESUME_TRUTH recovered=(\d+) pending=(\d+)',line)
            if match:
                assert int(match[2])==0
                counts[rank,int(match[1])]+=1
    assert len(work)==4*per and sum(counts.values())==4*per and bins
    return work,bins,counts


def verify(control,path,per=32):
    assert (control/'stack.sha256').read_bytes()==(path/'stack.sha256').read_bytes()
    assert (control/'inputs').read_text().splitlines()[:3]==(path/'inputs').read_text().splitlines()[:3]
    a,b=signatures(control,per),signatures(path,per)
    assert a[0]==b[0],'track counters differ'
    assert a[1]==b[1],'draw or process histograms differ'
    assert a[2]==b[2],'suspended truth differs'
    print(json.dumps(dict(events=len(b[0]),histogram_bins=len(b[1]),cost=measure(path,per)),indent=2))


if __name__=='__main__':
    verify(*map(Path,sys.argv[1:3]),per=int(sys.argv[3]) if len(sys.argv)>3 else 32)
