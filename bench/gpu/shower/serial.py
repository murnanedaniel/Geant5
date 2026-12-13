"""Keep the first copy of each serial event, checking fingerprints before and after."""
from pathlib import Path
import json
import sys

import ROOT
import uproot

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"gate"))
from bitwise import EVENT_NUMBER, fingerprint


def unique_file(origin, dest, n, source, reorder=False):
    original=fingerprint(origin)
    assert not original['duplicate_copies_differing_by_collection']
    with uproot.open(origin) as f:
        ids=[int(v[0]) for v in f["events"][EVENT_NUMBER].array()]
    with source.open() as f:
        expected=[int(line.split()[1]) for line in f if line.startswith('E ')][:n]
    assert len(set(expected))==len(expected)==n and set(ids)==set(expected), ids
    if not reorder:
        assert list(dict.fromkeys(ids))==expected,ids
    keep=[ids.index(i) for i in expected]
    src=ROOT.TFile.Open(str(origin))
    dst=ROOT.TFile.Open(str(dest),"CREATE")
    for name in sorted({k.GetName() for k in src.GetListOfKeys()}):
        obj=src.Get(name)
        dst.cd()
        if name=='events':
            new=obj.CloneTree(0)
            for i in keep:
                assert obj.GetEntry(i)>0
                assert new.Fill()>0
        elif obj.InheritsFrom("TTree"):
            new=obj.CloneTree(-1,"fast")
        else:
            obj.Write(name)
    dst.Write()
    dst.Close()
    src.Close()
    clean=fingerprint(dest)
    assert clean['entries']==n and clean['events']==original['events']
    with uproot.open(dest) as f:
        assert [int(v[0]) for v in f['events'][EVENT_NUMBER].array()]==expected
    report=dict(entries=len(ids),indices=keep,collections=len(clean['collections']),
                identical=True,events=clean['events'])
    dest.with_suffix('.json').write_text(json.dumps(report,indent=1))
    print(origin, len(ids), n, 'verified', flush=True)


if __name__=='__main__':
    assert len(sys.argv)==5 or sys.argv[5:]==['reorder']
    unique_file(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),Path(sys.argv[4]),len(sys.argv)==6)
