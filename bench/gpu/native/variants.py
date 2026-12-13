"""Reject incomplete streaming trials and compare delivery across binary variants."""
from pathlib import Path
import json
import sys
from continuous_summary import calculate,table

def read_variant(folder,out):
    out.mkdir(parents=True,exist_ok=True)
    status=int((folder/'exit_code').read_text())
    raw=(folder/'log').read_text()
    lines=raw.splitlines()
    identity=[int(l.split()[-1]) for l in lines if l.startswith('identity ')]
    audit=dict(code=status,keyed_checks=len(identity),differences=sum(identity))
    (out/'log.txt').write_text(raw)
    if status:
        audit['accepted']=False
        return audit,{}
    assert identity and max(identity)==0
    results=calculate(folder)
    for filename in ('rates.csv','stream.csv','assignment.csv','gpu.csv'):
        (out/filename).write_bytes((folder/filename).read_bytes())
    observed={}
    for x in table(folder/'stream.csv'):
        if x['hits']!='1':
            continue
        k=(x['rank'],x['part'])
        fields=tuple(x[i] for i in ['ends','returns','births','records','cells','hash'])
        assert observed.setdefault(k,fields)==fields
    memory=[int(l.split()[2]) for l in lines if l.startswith('resident ')]
    assert len(memory)==4 and max(memory)<32000000000
    audit.update(results,accepted=True,allocated=max(memory))
    if folder.name in ('compact','ordinary','cached','banks32','overlap32','lean32','coalesced32','only32'):
        records={}
        for line in lines:
            if not line.startswith('roundtrip '):
                continue
            terms=dict(word.split('=') for word in line.split()[1:])
            key=terms['rank'],terms['part']
            fields=[int(terms[tag]) for tag in ('births','ends','polar','full','compact')]
            assert records.setdefault(key,fields)==fields
        assert len(records)==(4 if folder.name in ('banks32','overlap32','lean32','coalesced32','only32') else 8)
        full=sum(row[-2] for row in records.values())
        reduced=sum(row[-1] for row in records.values())
        audit.update(full_bytes=full,compact_bytes=reduced,saved_pct=100*(1-reduced/full))
    if folder.name in ('lean32','only32'):
        checks=[l.split() for l in lines if l.startswith('wire_only ')]
        assert len(checks)==8 and {(int(l[1]),int(l[2])) for l in checks}=={(r,s) for r in range(4) for s in range(2)}
    if folder.name in ('raw','coalesced32','only32'):
        checks=[l.split() for l in lines if l.startswith('input_fields ')]
        assert len(checks)==(8 if folder.name=='raw' else 4) and all(int(l[-1])==0 for l in checks)
        audit['roots']=sum(int(l[3]) for l in checks)
        assert audit['roots']==5181324
        times,=[l.split() for l in lines if l.startswith('raw_grouping_ms ')]
        audit['assignment_ms']=float(times[1])
        audit['packing_ms']=float(times[3])
    return audit,observed

def compare(root,dest,names):
    summaries={}
    reference=None
    for name in names:
        current,fields=read_variant(root/name,dest/name)
        if current['accepted'] and name not in ('raw','resident'):
            if reference is None:
                reference=fields
            else:
                assert reference==fields
        summaries[name]=current
    text=json.dumps(summaries,indent=2)+'\n'
    (dest/'summary.json').write_text(text)
    print(text)

if __name__=='__main__':
    compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
