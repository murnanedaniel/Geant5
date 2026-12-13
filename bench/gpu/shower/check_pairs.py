"""Recompute shifts and standard errors by perturbing one event weight at a time.

Use only the quantity definitions from the gate. For a ratio, both sums change
when the event's weight changes. An imaginary perturbation gives the derivative
without subtracting two nearly equal numbers.
"""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'gate'))
from physics_gate import BIASES, DOWNSTREAM, RATIOS


def load(files):
    parts=[]
    for path,expected in files.items():
        path=Path(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==expected
        parts.append(pd.read_parquet(path))
    df=pd.concat(parts,ignore_index=True).set_index(['run','gen_file','gen_event'])
    assert df.index.is_unique
    return df.sort_index()


def check(gate,dest):
    document=json.loads(gate.read_text())
    info=document['info']
    reference=load(info['reference_files_sha256'])
    candidate=load(info['test_files_sha256'])
    assert len(reference)==info['reference_events']
    reference=reference.loc[candidate.index]
    n=len(candidate)
    assert n==info['matched_events'] and reference.index.equals(candidate.index)
    expected={x['quantity']:x for x in document['quantities']}
    eps=1.e-18

    def sums(df):
        values={k:df[k].to_numpy(dtype=float) for k in df.columns}
        # Each element is the sum with a different event perturbed.
        return {k:v.sum()+1j*eps*v for k,v in values.items()}
    one,two=sums(reference),sums(candidate)
    reduced=[]

    def compare(name,d):
        row=expected[name]
        shift=float(d[0].real)
        slopes=d.imag/eps
        se=float(slopes.std(ddof=1)*np.sqrt(n))
        assert math.isclose(shift,row['rel_diff'],abs_tol=1.e-12),name
        assert math.isclose(se,row['std_err'],abs_tol=1.e-12),name
        reduced.append(dict(quantity=name,shift=shift,standard_error=se,
                            largest_abs_weight_derivative=float(abs(slopes).max())))

    for name in DOWNSTREAM:
        compare(name,two[name]/one[name]-1)
    for name,a,b in RATIOS:
        compare(name,(two[a]*one[b])/(two[b]*one[a])-1)
    for name,a,b,width in BIASES:
        compare(name,(two[a]*one[b]/two[b]-one[a])/one[width])
    assert len(reduced)==len(expected)==66
    with dest.open('w',newline='') as stream:
        out=csv.DictWriter(stream,list(reduced[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(reduced)
    print('verified',n,'pairs and',len(reduced),'weight derivatives')


if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]))
