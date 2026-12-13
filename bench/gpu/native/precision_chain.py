"""Development influence statistics after reconstruction. No qualification decision."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'gate'))
from physics_gate import DOWNSTREAM, RATIOS, BIASES, Invalid, mean_inf, ratio_inf, shift


def load(folder):
    for stage in ('digi','pandora','tables'):
        result = json.loads((folder/(stage+'.json')).read_text())
        assert result['units_ok']==1 and result['cml_commit']=='8e27d4c3dfddd14c4b2ff91989fbce837ba5d9a3'
        assert [int(x['unit']) for x in result['per_unit']]==[32]
        assert result['per_unit'][0]['rc']==result['per_unit'][0]['rc_container']==0
    data = pd.read_parquet(folder/'run_1032.parquet')
    assert data.run.eq(1032).all() and sorted(data.gen_event)==list(range(32))
    assert data.gen_file.nunique()==1
    return data.set_index(['run','gen_file','gen_event']).sort_index()


def scores(root, audit):
    ref=load(root/'record')
    plan = [(name, (name,), None) for name in DOWNSTREAM]
    plan += [(name, (a,b), None) for name,a,b in RATIOS]
    plan += [(name, (a,b), (width,b)) for name,a,b,width in BIASES]
    assert len(plan)==66
    control='placebo' if 'placebo' in audit else 'parents'
    assert set(audit)=={'ordinary','independent',control,'consume'}
    for arm in ['ordinary','independent',control,'consume']:
        trial=load(root/arm)
        assert trial.index.equals(ref.index)
        for row in audit[arm]['events']:
            i=row['event']
            assert row['reference']==ref.tracker_simhits.iloc[i]
            assert row['candidate']==trial.tracker_simhits.iloc[i]
        for name, cols, scale in plan:
            row=dict(arm=arm, quantity=name, pairs=len(ref), error='', estimate='', se='', dispersion='',
                     power_at_zero='', projected_pairs_90='')
            evaluate=mean_inf if len(cols)==1 else ratio_inf
            try:
                first=evaluate(ref,*cols)
                second=evaluate(trial,*cols)
                norm=ratio_inf(ref,*scale) if scale else first
                if scale and norm[0]<=0:
                    raise Invalid('nonpositive width')
                delta,se=shift(*first,*second,*norm,True)
            except Invalid as problem:
                row['error']=str(problem)
            else:
                sd=se*math.sqrt(len(ref))
                power=1. if not se else max(0.,2*statistics.NormalDist().cdf(.001/se-2)-1)
                row.update(estimate=delta, se=se, dispersion=sd, power_at_zero=power,
                           projected_pairs_90=math.ceil((3.645*sd/.001)**2))
            yield row


if __name__=='__main__':
    out=Path(sys.argv[1])
    values=list(scores(out,json.loads(Path(sys.argv[2]).read_text())))
    with (out/'precision.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(values[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(values)
    for arm in dict.fromkeys(v['arm'] for v in values):
        valid=[v for v in values if v['arm']==arm and not v['error']]
        print(arm,'stable',len(valid),'worst projection',max(v['projected_pairs_90'] for v in valid))
