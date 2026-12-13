"""Descriptive checks of possible single-event dependence after the frozen gate."""
from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'shower'))
from check_pairs import load, DOWNSTREAM


def inspect(path):
    doc=json.loads(path.read_text())
    info=doc['info']
    test=load(info['test_files_sha256'])
    ref=load(info['reference_files_sha256']).loc[test.index]
    assert len(test)==info['matched_events']==1024 and test.index.equals(ref.index)
    runs=test.index.get_level_values('run').to_numpy()
    assert set(runs)=={1032,1034,1036,1038}
    report={}
    deltas={}
    for q in doc['quantities']:
        if q['verdict']!='fail':
            continue
        key=q['quantity']
        assert key in DOWNSTREAM
        a=ref[key].to_numpy(dtype=float)
        b=test[key].to_numpy(dtype=float)
        assert abs(b.sum()/a.sum()-1-q['rel_diff'])<1.e-12
        delta=b-a
        deltas[key]=delta
        loo=100*(delta.sum()-delta)/(a.sum()-a)
        assert np.isfinite(loo).all()
        by_file={}
        for run in sorted(set(runs)):
            take=runs==run
            assert take.sum()==256
            by_file[int(run)]=float(100*delta[take].sum()/a[take].sum())
        report[key]=dict(shift_pct=q['rel_diff']*100,one_removed_min_pct=float(loo.min()),
                         one_removed_max_pct=float(loo.max()),file_shift_pct=by_file)
    assert len(report)==4
    corr=np.corrcoef(deltas['tracker_simhits_det2'],deltas['tracker_hits_det2'])[0,1]
    return dict(source=path.parent.name,paired_events=len(test),tracker_change_correlation=float(corr),results=report)


if __name__=='__main__':
    Path(sys.argv[2]).write_text(json.dumps(inspect(Path(sys.argv[1])),indent=2,allow_nan=False)+'\n')
