"""Independently reconstruct all interval decisions from the paired gate record."""
import csv
import json
import math
from pathlib import Path
import sys


def verify(path,out):
    gate=json.loads(path.read_text())
    stats=gate['info']
    rows=gate['quantities']
    assert stats['paired'] and stats['matched_events']==stats['test_events']==stats['subset_events']
    assert len(rows)==len({r['quantity'] for r in rows})==stats['quantities_of_the_full_list']==66
    assert stats['threshold']==0.001 and stats['alpha']==0.05
    z=stats['familywise_z']
    assert abs(math.erfc(z/math.sqrt(2))*len(rows)-0.05)<1.e-12
    report=[]
    for r in rows:
        d=r['rel_diff']
        se=r['std_err']
        assert se>=0 and math.isfinite(se) and math.isfinite(d)
        low,high=d-2*se,d+2*se
        decision='unresolved'
        if stats['all_identical']:
            assert se==d==0
            decision='identical'
        elif low>0.001 or high< -0.001:
            decision='fail'
        elif low> -0.001 and high<0.001:
            decision='pass'
        stands=d-z*se>0.001 or d+z*se< -0.001
        power=1 if not se else max(0,math.erf((0.001/se-2)/math.sqrt(2)))
        assert r['verdict']==decision and r['fail_stands_familywise']==stands
        assert abs(power-r['pass_probability_at_zero_shift'])<1.e-12
        report.append(dict(quantity=r['quantity'],shift_pct=d*100,two_se_pct=se*200,
                           low_pct=low*100,high_pct=high*100,power=power,
                           verdict=decision,stands=int(stands)))
    for name in ('identical','pass','fail','unresolved'):
        assert sum(r['verdict']==name for r in report)==stats[name]
    assert sum(r['stands'] for r in report)==stats['fail_stands_familywise']
    assert sum(r['power']>=0.9 for r in report)==stats['pass_probability_at_least_0.9_at_zero_shift']
    with out.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(report[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(report)
    print(path, 'verified',len(rows),'paired quantities')


if __name__=='__main__':
    verify(Path(sys.argv[1]),Path(sys.argv[2]))
